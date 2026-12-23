"""Networks found by the last scan: only loaded when the user allows writing."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import RutxConfigEntry
from .entity import RutxEntity
from .parsers import MAIN


async def async_setup_entry(
    hass: HomeAssistant, entry: RutxConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    if (coordinator.data or {}).get("wireless_devices"):
        description = SelectEntityDescription(key="wifi_networks", translation_key="wifi_networks")
        async_add_entities([RutxWifiSelect(coordinator, description, "device", MAIN)])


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
