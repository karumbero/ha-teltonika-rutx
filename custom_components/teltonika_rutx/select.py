"""Wi-Fi networks found and WireGuard VPN: only loaded when the user allows writing."""

from __future__ import annotations

from typing import Any

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import RutxConfigEntry
from .entity import RutxEntity
from .parsers import MAIN

VPN_OFF = "off"


async def async_setup_entry(
    hass: HomeAssistant, entry: RutxConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    if (coordinator.data or {}).get("wireless_devices"):
        description = SelectEntityDescription(key="wifi_networks", translation_key="wifi_networks")
        async_add_entities([RutxWifiSelect(coordinator, description, "device", MAIN)])
    if coordinator.vpn_tunnels:
        description = SelectEntityDescription(key="vpn", translation_key="vpn", icon="mdi:vpn")
        async_add_entities([RutxVpnSelect(coordinator, description, "device", MAIN)])


class RutxWifiSelect(RutxEntity, SelectEntity):
    _entity_domain = "select"

    @property
    def options(self) -> list[str]:
        return list(self.coordinator.wifi_networks)

    @property
    def current_option(self) -> str | None:
        return self.coordinator.wifi_choice

    async def async_select_option(self, option: str) -> None:
        self.coordinator.wifi_choice = option
        self.coordinator.async_update_listeners()


class RutxVpnSelect(RutxEntity, SelectEntity):
    """Which WireGuard tunnel takes the traffic, if any."""

    _entity_domain = "select"

    @property
    def options(self) -> list[str]:
        return [VPN_OFF, *self.coordinator.vpn_tunnels]

    @property
    def current_option(self) -> str:
        return self.coordinator.vpn_current or VPN_OFF

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"status": self.coordinator.vpn_status}

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_vpn_select(None if option == VPN_OFF else option)
