"""Data coordinator: polls every feed independently and tolerantly."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    RutxAuthError,
    RutxClient,
    RutxConnectionError,
    RutxEndpointError,
    RutxError,
)
from .const import (
    DATA_USAGE_PATH,
    DATA_USAGE_PERIODS,
    DEVICE_PATH,
    DOMAIN,
    FEEDS,
    MOBILE_SET_PATH,
    SCAN_BUSY_CODES,
    UNAVAILABLE_STATUSES,
    VPN_CONNECT_TIMEOUT,
    WIFI_ADD_PATH,
    WIFI_SCAN_PATH,
    WIFI_CONNECT_TIMEOUT,
    WIFI_SET_PATH,
    WIFI_WEAK_SIGNAL,
    WIREGUARD_PEERS_PATH,
    WIREGUARD_SET_PATH,
    WRITE_FEEDS,
)
from .parsers import (
    MAIN,
    mobile_data,
    nested,
    normalize,
    num,
    external_wifi,
    iface_id,
    internet_exit,
    join_body,
    new_network_name,
    priority_metrics,
    routes_everything,
    scan_choices,
    txt,
    usage_totals,
    vpn_active,
    vpn_answers,
    wifi_names,
)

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
        write_client: RutxClient | None = None,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        self.client = client
        self.write_client = write_client
        self.feeds = {**FEEDS, **WRITE_FEEDS} if write_client else FEEDS
        self.device: dict[str, Any] = {}
        self.unavailable_feeds: dict[str, str] = {}
        self.last_errors: dict[str, str] = {}
        # External Wi-Fi: kept in memory only, never in states or on disk.
        self.wifi_networks: dict[str, dict[str, Any]] = {}
        self.wifi_choice: str | None = None
        self.wifi_password = ""
        self.wifi_status: dict[str, Any] = {"state": "idle", "message": "", "ssid": None}
        self._wifi_task: asyncio.Task[None] | None = None
        # WireGuard tunnels that take all the traffic: {instance: is it one?}.
        self._vpn_known: dict[str, bool] = {}
        self._vpn_failed = False  # the last attempt got no answer or was rejected
        self._vpn_task: asyncio.Task[None] | None = None
        self._vpn_lock = asyncio.Lock()
        self._vpn_checked: str | None = None  # tunnel seen answering; the poll may lag behind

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

        for feed, path in self.feeds.items():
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

        if self.write_client:
            await self._async_find_vpns(data.get("wireguard", {}))
            wifi_names(data.get("wifi_config", {}), data.get("wireless_devices", {}))
            data["mobile_data"] = mobile_data(data.get("mobile_config", {}), data.get("modems", {}))
            data["wifi_external"] = external_wifi(
                data.get("wifi_config", {}), data.get("wireless", {}), data.get("interfaces", {}),
                data.get("mobile_config", {}), data.get("wireless_devices", {}),
            )
            data["internet_exit"] = {MAIN: internet_exit(
                data.get("mobile_config", {}), data.get("interfaces", {}), data["wifi_external"]
            )}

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

    async def async_wifi_scan(self) -> None:
        """Look for networks on every radio (the router's own Wi-Fi may blink)."""
        assert self.write_client is not None
        if self.wifi_in_use or self.wifi_busy:
            raise HomeAssistantError("There is an external Wi-Fi already: disconnect it first")
        radios = (self.data or {}).get("wireless_devices", {})
        results: dict[str, Any] = {}
        error: RutxError | None = None
        for radio in radios:
            for _ in range(5):
                try:
                    results[radio] = await self.write_client.write(
                        "POST", WIFI_SCAN_PATH, {"device": radio}, timeout=40
                    )
                    break
                except RutxEndpointError as err:
                    error = err
                    if err.code not in SCAN_BUSY_CODES:
                        break
                    await asyncio.sleep(5)
                except RutxError as err:
                    error = err
                    break
        if not results:
            raise HomeAssistantError(f"The router could not scan: {error}")
        self.wifi_networks = scan_choices(results, radios)
        if self.wifi_choice not in self.wifi_networks:
            self.wifi_choice = None
        self.async_update_listeners()

    # --- WireGuard VPN ----------------------------------------------------------
    # Only one tunnel at a time: they take all the traffic and may share the port.

    async def _async_find_vpns(self, config: dict[str, dict[str, Any]]) -> None:
        """Ask once per instance whether it takes all the traffic."""
        for ident in config:
            if ident in self._vpn_known:
                continue
            try:
                peers = await self.client.get(WIREGUARD_PEERS_PATH.format(item=ident))
            except RutxAuthError as err:
                raise ConfigEntryAuthFailed(str(err)) from err
            except RutxConnectionError as err:
                raise UpdateFailed(f"Cannot reach router: {err}") from err
            except RutxEndpointError as err:
                _LOGGER.debug("WireGuard peers of %s not available: %s", ident, err)
                peers = None
            self._vpn_known[ident] = routes_everything(peers)

    @property
    def vpn_tunnels(self) -> list[str]:
        return [k for k in (self.data or {}).get("wireguard", {}) if self._vpn_known.get(k)]

    @property
    def vpn_current(self) -> str | None:
        """The tunnel enabled on the router, also if it was changed there."""
        return next(iter(vpn_active((self.data or {}).get("wireguard", {}), self.vpn_tunnels)), None)

    @property
    def vpn_busy(self) -> bool:
        return self._vpn_task is not None and not self._vpn_task.done()

    @property
    def vpn_status(self) -> str:
        """idle, connecting, connected or error, from what the router says now."""
        if self.vpn_busy:
            return "connecting"
        current = self.vpn_current
        if current is None:
            return "error" if self._vpn_failed else "idle"
        if current == self._vpn_checked or vpn_answers((self.data or {}).get("interfaces", {}), current):
            return "connected"
        return "error"

    async def async_vpn_select(self, tunnel: str | None) -> None:
        """Turn on one tunnel (and the others off), or all off with ``None``."""
        async with self._vpn_lock:
            # A new choice replaces the one still connecting: never make the user wait for it.
            if self._vpn_task is not None and not self._vpn_task.done():
                self._vpn_task.cancel()
                await asyncio.wait([self._vpn_task])
            await self._async_vpn_apply(tunnel)

    async def _async_vpn_apply(self, tunnel: str | None) -> None:
        assert self.write_client is not None
        self._vpn_failed = False
        self._vpn_checked = None
        try:
            was_on = await self._async_vpn_off(except_for=tunnel)
            if tunnel is None:
                return
            if tunnel not in was_on:
                await self.write_client.write(
                    "PUT", WIREGUARD_SET_PATH.format(item=tunnel), {"enabled": "1"}, timeout=40
                )
            self._vpn_task = self.config_entry.async_create_background_task(
                self.hass, self._async_vpn_check(tunnel), "teltonika_rutx_vpn_check"
            )
        except RutxError as err:
            self._vpn_failed = True
            raise HomeAssistantError(f"The router rejected the change: {err}") from err
        finally:
            await self.async_request_refresh()

    async def _async_vpn_off(self, except_for: str | None = None) -> list[str]:
        """Turn off the tunnels that are on (asking the router, not the last poll); return them."""
        assert self.write_client is not None
        config = normalize("wireguard", await self._async_get(FEEDS["wireguard"]))
        active = vpn_active(config, self.vpn_tunnels)
        for ident in active:
            if ident != except_for:
                await self.write_client.write(
                    "PUT", WIREGUARD_SET_PATH.format(item=ident), {"enabled": "0"}, timeout=40
                )
        return active

    async def _async_vpn_check(self, tunnel: str) -> None:
        """Without an answer from the VPN there is no internet: turn it off and say so."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + VPN_CONNECT_TIMEOUT
        while loop.time() < deadline:
            await asyncio.sleep(5)
            try:
                interfaces = normalize("interfaces", await self.client.get(FEEDS["interfaces"]))
            except RutxError as err:
                _LOGGER.debug("VPN check, router not answering yet: %s", err)
                continue
            if vpn_answers(interfaces, tunnel):
                self._vpn_checked = tunnel
                await self.async_request_refresh()
                return
        self._vpn_failed = True
        off = False
        for _ in range(5):
            try:
                await self._async_vpn_off()
                off = True
                break
            except RutxError as err:
                _LOGGER.warning("Could not turn off the VPN %s: %s", tunnel, err)
                await asyncio.sleep(10)
        es = self.hass.config.language == "es"
        if off:
            message = (f"{tunnel} no ha respondido en {VPN_CONNECT_TIMEOUT} s y se ha apagado." if es
                       else f"{tunnel} did not answer in {VPN_CONNECT_TIMEOUT} s and was turned off.")
        else:
            message = (f"{tunnel} no responde y no se ha podido apagar: apágalo en el router." if es
                       else f"{tunnel} does not answer and could not be turned off: do it on the router.")
        _LOGGER.warning("VPN: %s", message)
        persistent_notification.async_create(self.hass, message, "VPN", f"{DOMAIN}_vpn")
        await self.async_request_refresh()

    # --- External Wi-Fi ---------------------------------------------------------
    # What the router does (RutOS 7.26, checked on a RUTX11):
    # * one client per radio at most (a second one is refused);
    # * a client created with a network name gets its WAN at once, named so but
    #   with an id of the router's choice (``wan1``, ``wan2``...), last in priority;
    # * deleting the client deletes its WAN (and its failover row) too;
    # * adding or removing a client restarts that radio: the router's own Wi-Fi
    #   on that band drops for ~20-25 s.
    # The SIMs' failover is never touched (turning its ping on cut the internet).

    def _set_wifi_status(self, state: str, message: str, ssid: str | None = None) -> None:
        self.wifi_status = {"state": state, "message": message, "ssid": ssid}
        self.async_update_listeners()

    @property
    def wifi_in_use(self) -> bool:
        """An external Wi-Fi is set on the router: disconnect it before another scan/connect."""
        return bool((self.data or {}).get("wifi_external"))

    @property
    def wifi_busy(self) -> bool:
        return self._wifi_task is not None and not self._wifi_task.done()

    async def async_wifi_connect(self) -> None:
        """Check the input and start connecting in the background (takes 1-3 min)."""
        assert self.write_client is not None
        if self.wifi_busy:
            raise HomeAssistantError("Already connecting or disconnecting, wait for it to finish")
        if self.wifi_in_use:
            raise HomeAssistantError("There is an external Wi-Fi already: disconnect it first")
        network = self.wifi_networks.get(self.wifi_choice or "")
        if network is None:
            raise HomeAssistantError("Scan and choose a network first")
        password = self.wifi_password
        if network["encryption"] not in ("none", "owe") and len(password) < 8:
            raise HomeAssistantError("Type the network password (at least 8 characters)")
        self.wifi_password = ""
        self._wifi_task = self.config_entry.async_create_background_task(
            self.hass, self._async_wifi_join(network, password), "teltonika_rutx_wifi_connect"
        )

    async def _async_get(self, path: str) -> Any:
        """Read, retrying while the router reloads its network."""
        for attempt in range(6):
            try:
                return await self.client.get(path)
            except RutxConnectionError:
                if attempt == 5:
                    raise
                await asyncio.sleep(5)
        return None

    async def _async_external(self) -> dict[str, dict[str, Any]]:
        """Fresh state of every external Wi-Fi, straight from the router."""
        return external_wifi(
            normalize("wifi_config", await self._async_get(WRITE_FEEDS["wifi_config"])),
            normalize("wireless", await self._async_get(FEEDS["wireless"])),
            normalize("interfaces", await self._async_get(FEEDS["interfaces"])),
            normalize("mobile_config", await self._async_get(WRITE_FEEDS["mobile_config"])),
            (self.data or {}).get("wireless_devices", {}),
        )

    async def _async_delete_client(self, item: dict[str, Any]) -> None:
        """Delete one client and check its WAN went with it (delete the WAN if not)."""
        assert self.write_client is not None
        try:
            await self.write_client.write("DELETE", WIFI_SET_PATH.format(item=item["id"]), timeout=40)
        except RutxEndpointError as err:
            if err.status != 404:
                raise
        for _ in range(12):
            await asyncio.sleep(5)
            wans = normalize("mobile_config", await self._async_get(WRITE_FEEDS["mobile_config"]))
            if not item.get("network") or iface_id(wans, item["network"]) is None:
                return
        wan = iface_id(wans, item["network"])
        if wan and wan not in ("lan", "wan", "wan6") and wans.get(wan, {}).get("proto") != "wwan":
            await self.write_client.write("DELETE", MOBILE_SET_PATH.format(item=wan), timeout=40)

    async def _async_wifi_join(self, network: dict[str, Any], password: str) -> None:
        assert self.write_client is not None
        ssid = network["ssid"]
        label = f"{ssid} ({network.get('band') or network['radio']})"
        try:
            # 1. Only one external Wi-Fi at a time: remove the ones there are.
            for item in (await self._async_external()).values():
                self._set_wifi_status("connecting", f"Quitando {item['ssid']}…", ssid)
                await self._async_delete_client(item)
            # 2. Add the client with its own network (the router makes the WAN).
            self._set_wifi_status("connecting", f"Conectando a {label}…", ssid)
            wifi_config = normalize("wifi_config", await self._async_get(WRITE_FEEDS["wifi_config"]))
            wans = normalize("mobile_config", await self._async_get(WRITE_FEEDS["mobile_config"]))
            name = new_network_name(wifi_config, wans)
            created = await self.write_client.write(
                "POST", WIFI_ADD_PATH, join_body(network, password, name), timeout=40
            )
            client_id = str((created or {}).get("id") or "")
            # 3. Wait until it is really connected: associated, WAN up, with an IP.
            item: dict[str, Any] = {}
            seen: set[str] = set()
            loop = asyncio.get_running_loop()
            deadline = loop.time() + WIFI_CONNECT_TIMEOUT
            while loop.time() < deadline:
                await asyncio.sleep(5)
                found = await self._async_external()
                item = next((v for v in found.values()
                             if v["id"] == client_id or v.get("network") == name), {})
                if item.get("wpa_state"):
                    seen.add(item["wpa_state"])
                if item.get("state") == "connected":
                    break
            else:
                if item:
                    await self._async_delete_client(item)
                if seen & {"4WAY_HANDSHAKE", "GROUP_HANDSHAKE"}:
                    why = "¿contraseña incorrecta?"
                elif seen & {"ASSOCIATING", "ASSOCIATED", "AUTHENTICATING"}:
                    why = "la red no acepta la conexión o la señal es muy débil"
                else:
                    why = "no encuentra la red (fuera de alcance)"
                self._set_wifi_status("error", f"No se ha podido conectar a {label}: {why}", ssid)
                return
            # 4. Connected: its WAN goes right after the cable, before the SIMs.
            wans = normalize("mobile_config", await self._async_get(WRITE_FEEDS["mobile_config"]))
            for iface, metric in priority_metrics(wans, item["wan"], True).items():
                await self.write_client.write(
                    "PUT", MOBILE_SET_PATH.format(item=iface), {"metric": metric}, timeout=40
                )
            weak = item.get("signal") is not None and item["signal"] < WIFI_WEAK_SIGNAL
            note = " · señal débil, irá lenta" if weak else ""
            self._set_wifi_status(
                "connected",
                f"Conectado a {label} · IP {item.get('ip')} · {item.get('signal')} dBm{note}",
                ssid,
            )
        except (RutxError, HomeAssistantError) as err:
            _LOGGER.warning("External Wi-Fi %s: %s", ssid, err)
            self._set_wifi_status("error", f"Error con {label}: {err}", ssid)
        finally:
            await self.async_request_refresh()

    async def async_wifi_disconnect(self, key: str) -> None:
        """Delete one external Wi-Fi (and its WAN), like Delete on the router's SSID."""
        assert self.write_client is not None
        if self.wifi_busy:
            raise HomeAssistantError("Already connecting or disconnecting, wait for it to finish")
        item = (self.data or {}).get("wifi_external", {}).get(key)
        if item is None:
            raise HomeAssistantError("That external Wi-Fi is no longer on the router")
        self._set_wifi_status("connecting", f"Desconectando {item['ssid']}…", item["ssid"])
        try:
            await self._async_delete_client(item)
        except RutxError as err:
            self._set_wifi_status("error", f"No se ha podido quitar {item['ssid']}: {err}", item["ssid"])
            raise HomeAssistantError(f"The router rejected the change: {err}") from err
        self._set_wifi_status("disconnected", "Desconectado", item["ssid"])
        await self.async_request_refresh()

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
