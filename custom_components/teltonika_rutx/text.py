"""Password for the external Wi-Fi: write-only, never shown or recorded."""

from __future__ import annotations

from homeassistant.components.text import TextEntity, TextEntityDescription, TextMode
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
        description = TextEntityDescription(key="wifi_password", translation_key="wifi_password")
        async_add_entities([RutxWifiPassword(coordinator, description, "device", MAIN)])


class RutxWifiPassword(RutxEntity, TextEntity):
    _entity_domain = "text"
    _attr_mode = TextMode.PASSWORD
    _attr_native_max = 63

    @property
    def native_value(self) -> str:
        return ""

    async def async_set_value(self, value: str) -> None:
        self.coordinator.wifi_password = value
