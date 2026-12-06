"""Data coordinator: polls every feed independently and tolerantly."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    RutxAuthError,
    RutxClient,
    RutxConnectionError,
    RutxEndpointError,
)
from .const import DATA_USAGE_PATH, DATA_USAGE_PERIODS, DEVICE_PATH, DOMAIN, FEEDS, UNAVAILABLE_STATUSES
from .parsers import MAIN, nested, normalize, num, txt, usage_totals

_LOGGER = logging.getLogger(__name__)


class RutxCoordinator(DataUpdateCoordinator[dict[str, dict[str, dict[str, Any]]]]):
    """Holds ``data[feed][item_id] -> item``."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: RutxClient,
        scan_interval: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        self.client = client
        self.device: dict[str, Any] = {}
        self.unavailable_feeds: dict[str, str] = {}
        self.last_errors: dict[str, str] = {}

    async def async_load_device(self) -> None:
        """Fetch static device info once (model, firmware, serial)."""
        try:
            self.device = await self.client.get(DEVICE_PATH) or {}
        except RutxEndpointError as err:
            _LOGGER.debug("Device info unavailable: %s", err)
            self.device = {}

    @property
    def serial(self) -> str:
        return txt(nested(self.device, "mnfinfo", "serial")) or self.client.host

    @property
    def device_info(self) -> DeviceInfo:
        static = self.device.get("static") if isinstance(self.device, dict) else None
        static = static if isinstance(static, dict) else {}
        return DeviceInfo(
            identifiers={(DOMAIN, self.serial)},
            manufacturer="Teltonika",
            model=txt(static.get("device_name")) or txt(static.get("model")),
            name=self.config_entry.title,
            sw_version=txt(static.get("fw_version")),
            hw_version=txt(nested(self.device, "mnfinfo", "hwver")),
            configuration_url=self.client.web_url,
        )

    async def _async_update_data(self) -> dict[str, dict[str, dict[str, Any]]]:
        data: dict[str, dict[str, dict[str, Any]]] = dict(self.data or {})
        data["device"] = normalize("device", self._device_summary())
        got_any = False

        for feed, path in FEEDS.items():
            if feed in self.unavailable_feeds:
                continue
            try:
                raw = await self.client.get(path)
            except RutxAuthError as err:
                raise ConfigEntryAuthFailed(str(err)) from err
            except RutxConnectionError as err:
                raise UpdateFailed(f"Cannot reach router: {err}") from err
            except RutxEndpointError as err:
                if err.status in UNAVAILABLE_STATUSES:
                    self.unavailable_feeds[feed] = str(err)
                    data.pop(feed, None)
                    _LOGGER.info("Feed %s not available on this router (%s)", feed, err)
                else:
                    self.last_errors[feed] = str(err)
                    _LOGGER.debug("Feed %s failed, keeping previous data: %s", feed, err)
                continue
            self.last_errors.pop(feed, None)
            data[feed] = normalize(feed, raw)
            got_any = True

        if "modems" in data:
            usage = await self._async_data_usage(data["modems"])
            if usage:
                data["data_usage"] = usage
            else:
                data.pop("data_usage", None)

        if not got_any and not self.data:
            raise UpdateFailed("The router answered but no data feed was usable")
        return data

    async def _async_data_usage(self, modems: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        """Day/week/month traffic per modem and SIM (read-only, tolerant)."""
        out: dict[str, dict[str, Any]] = {}
        for modem_id, modem in modems.items():
            sims = int(num(modem.get("sim_count")) or 1)
            for sim in range(1, max(sims, 1) + 1):
                item: dict[str, Any] = {"name": f"SIM {sim}", "modem": modem_id, "sim": sim}
                for period in DATA_USAGE_PERIODS:
                    path = DATA_USAGE_PATH.format(period=period, modem=modem_id, sim=sim)
                    if path in self.unavailable_feeds:
                        continue
                    try:
                        raw = await self.client.get(path)
                    except RutxAuthError as err:
                        raise ConfigEntryAuthFailed(str(err)) from err
                    except RutxConnectionError as err:
                        raise UpdateFailed(f"Cannot reach router: {err}") from err
                    except RutxEndpointError as err:
                        # An empty or absent SIM slot answers with an error: skip it quietly.
                        self.unavailable_feeds[path] = str(err)
                        _LOGGER.debug("Data usage %s not available: %s", path, err)
                        continue
                    totals = usage_totals(raw)
                    if totals:
                        item[f"rx_{period}"] = totals["rx"]
                        item[f"tx_{period}"] = totals["tx"]
                        item[f"buckets_{period}"] = totals["buckets"]
                if any(k.startswith("rx_") for k in item):
                    out[f"{modem_id}_sim{sim}"] = item
        return out

    def _device_summary(self) -> dict[str, Any]:
        static = self.device.get("static") if isinstance(self.device, dict) else None
        mnf = self.device.get("mnfinfo") if isinstance(self.device, dict) else None
        out: dict[str, Any] = {}
        if isinstance(static, dict):
            out.update(
                fw_version=static.get("fw_version"),
                kernel=static.get("kernel"),
                model=static.get("model"),
                device_name=static.get("device_name"),
                hostname=static.get("hostname"),
                cpu_count=static.get("cpu_count"),
                cpu_model=static.get("system"),
                build_date=static.get("fw_build_date"),
                board_name=static.get("board_name"),
            )
        if isinstance(mnf, dict):
            out.update(
                hwver=mnf.get("hwver"),
                blver=mnf.get("blver"),
                serial=mnf.get("serial"),
                mac=mnf.get("mac"),
                mac_eth=mnf.get("macEth"),
                batch=mnf.get("batch"),
            )
        return {k: v for k, v in out.items() if v is not None}
