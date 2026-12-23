"""Buttons: only loaded when the user allows writing."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import RutxConfigEntry
from .api import RutxError
from .const import SWITCH_SIM_PATH
from .coordinator import RutxCoordinator
from .entity import RutxEntity, async_setup_per_item
from .parsers import MAIN, num


async def _switch_sim(coordinator: RutxCoordinator, modem: str) -> None:
    assert coordinator.write_client is not None
    try:
        await coordinator.write_client.write("POST", SWITCH_SIM_PATH.format(item=modem))
    except RutxError as err:
        raise HomeAssistantError(f"The router rejected the change: {err}") from err
    # A SIM that was refused before may have data now: ask again.
    for path in [p for p in coordinator.unavailable_feeds if p.startswith("data_usage/")]:
        del coordinator.unavailable_feeds[path]
    await coordinator.async_request_refresh()


@dataclass(frozen=True, kw_only=True)
class RutxButtonDescription(ButtonEntityDescription):
    """Button and what it does."""

    press_fn: Callable[[RutxCoordinator, str], Awaitable[None]]


SWITCH_SIM = RutxButtonDescription(
    key="modem_switch_sim", translation_key="modem_switch_sim", press_fn=_switch_sim
)
WIFI_BUTTONS = (
    RutxButtonDescription(key="wifi_scan", translation_key="wifi_scan",
        press_fn=lambda c, _: c.async_wifi_scan()),
    RutxButtonDescription(key="wifi_connect", translation_key="wifi_connect",
        press_fn=lambda c, _: c.async_wifi_connect()),
)

WIFI_DISCONNECT = RutxButtonDescription(
    key="ext_wifi_disconnect", translation_key="ext_wifi_disconnect", icon="mdi:wifi-remove",
    press_fn=lambda c, key: c.async_wifi_disconnect(key),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: RutxConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    data = coordinator.data or {}
    buttons = [
        RutxButton(coordinator, SWITCH_SIM, "modems", modem)
        for modem, item in data.get("modems", {}).items()
        if (num(item.get("sim_count")) or 0) > 1
    ]
    if data.get("wireless_devices"):
        buttons += [RutxButton(coordinator, desc, "device", MAIN) for desc in WIFI_BUTTONS]
    async_add_entities(buttons)
    if data.get("wireless_devices"):
        async_setup_per_item(
            coordinator, async_add_entities, "wifi_external",
            lambda coord, key: RutxWifiDisconnectButton(coord, WIFI_DISCONNECT, "wifi_external", key),
            entry.async_on_unload,
        )


class RutxButton(RutxEntity, ButtonEntity):
    entity_description: RutxButtonDescription
    _entity_domain = "button"

    @property
    def available(self) -> bool:
        # Scan and connect wait until the external Wi-Fi in use is disconnected.
        if self.entity_description.key in ("wifi_scan", "wifi_connect"):
            if self.coordinator.wifi_in_use or self.coordinator.wifi_busy:
                return False
        return super().available

    async def async_press(self) -> None:
        await self.entity_description.press_fn(self.coordinator, self._item_id)


class RutxWifiDisconnectButton(RutxButton):
    """Deletes one external Wi-Fi (and its WAN), like Delete on that SSID in the router."""

    @property
    def name(self) -> str:
        item = self._item or {}
        return f"{item.get('ssid', '')} ({item.get('band', '')})"
