"""GPS position of the router as a device tracker."""

from __future__ import annotations

from homeassistant.components.device_tracker import SourceType, TrackerEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import RutxConfigEntry
from .coordinator import RutxCoordinator
from .parsers import MAIN, build_entity_id, num


async def async_setup_entry(
    hass: HomeAssistant, entry: RutxConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    added = False

    @callback
    def _add() -> None:
        nonlocal added
        if not added and MAIN in (coordinator.data or {}).get("gps", {}):
            added = True
            async_add_entities([RutxGpsTracker(coordinator)])

    _add()
    entry.async_on_unload(coordinator.async_add_listener(_add))


class RutxGpsTracker(CoordinatorEntity[RutxCoordinator], TrackerEntity):
    """Router position, available only with a valid GPS fix."""

    _attr_has_entity_name = True
    _attr_translation_key = "gps_location"

    def __init__(self, coordinator: RutxCoordinator) -> None:
        super().__init__(coordinator)
        self.entity_description = EntityDescription(key="gps_location", translation_key="gps_location")
        self._attr_unique_id = f"{coordinator.serial}_gps_location"
        self.entity_id = build_entity_id(
            "device_tracker", coordinator.config_entry.title, "gps", "", MAIN, "location"
        )
        self._attr_device_info = coordinator.device_info

    @property
    def _gps(self) -> dict:
        return (self.coordinator.data or {}).get("gps", {}).get(MAIN, {})

    @property
    def available(self) -> bool:
        return super().available and self.latitude is not None and self.longitude is not None

    @property
    def source_type(self) -> SourceType:
        return SourceType.GPS

    @property
    def latitude(self) -> float | None:
        fix = num(self._gps.get("fix_status"))
        value = num(self._gps.get("latitude"))
        return float(value) if value is not None and fix else None

    @property
    def longitude(self) -> float | None:
        fix = num(self._gps.get("fix_status"))
        value = num(self._gps.get("longitude"))
        return float(value) if value is not None and fix else None

    @property
    def location_accuracy(self) -> float:
        acc = num(self._gps.get("accuracy"))
        return float(acc) if acc is not None else 0.0
