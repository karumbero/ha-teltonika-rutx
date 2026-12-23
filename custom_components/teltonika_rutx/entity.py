"""Shared entity base and generic, dynamic entity creation."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import RutxCoordinator
from .parsers import MAIN, build_entity_id

# Feeds where the entity name should show the item's own name instead of its id.
_NAME_FIELDS = {"modems": "name", "data_usage": "name", "wifi_config": "name", "wifi_external": "ssid"}

class RutxEntity(CoordinatorEntity[RutxCoordinator]):
    """Entity bound to one item of one feed."""

    _attr_has_entity_name = True
    _entity_domain = "sensor"

    def __init__(
        self,
        coordinator: RutxCoordinator,
        description: EntityDescription,
        feed: str,
        item_id: str,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._feed = feed
        self._item_id = item_id
        self._attr_unique_id = f"{coordinator.serial}_{feed}_{item_id}_{description.key}"
        self._attr_device_info = coordinator.device_info
        item = self._item or {}
        label = item.get(_NAME_FIELDS.get(feed, "")) or item_id
        self._attr_translation_placeholders = {"item": str(label)}
        self.entity_id = build_entity_id(
            self._entity_domain, coordinator.config_entry.title, feed, str(label), item_id, description.key
        )

    @property
    def _item(self) -> dict[str, Any] | None:
        return (self.coordinator.data or {}).get(self._feed, {}).get(self._item_id)

    @property
    def available(self) -> bool:
        return super().available and self._item is not None


def async_setup_dynamic(
    coordinator: RutxCoordinator,
    add_entities: AddEntitiesCallback,
    descriptions: Iterable[Any],
    factory: Callable[[RutxCoordinator, Any, str], RutxEntity],
    unload: Callable[[Callable[[], None]], None],
) -> None:
    """Create entities now and whenever new items/fields appear.

    An entity is only created when its field has a value in the router's
    response, so routers without a feature (GPS, Wi-Fi, 2nd modem...) simply
    get fewer entities instead of errors.
    """
    known: set[tuple[str, str, str]] = set()
    descs = list(descriptions)

    @callback
    def _add() -> None:
        new: list[RutxEntity] = []
        for desc in descs:
            for item_id, item in (coordinator.data or {}).get(desc.feed, {}).items():
                uid = (desc.feed, desc.key, item_id)
                if uid in known:
                    continue
                if desc.item_filter is not None and not desc.item_filter(item):
                    continue
                if desc.value_fn(item) is None:
                    continue
                known.add(uid)
                new.append(factory(coordinator, desc, item_id))
        if new:
            add_entities(new)

    _add()
    unload(coordinator.async_add_listener(_add))


def async_setup_per_item(
    coordinator: RutxCoordinator,
    add_entities: AddEntitiesCallback,
    feed: str,
    factory: Callable[[RutxCoordinator, str], RutxEntity],
    unload: Callable[[Callable[[], None]], None],
) -> None:
    """One entity per item of ``feed`` that comes and goes with the item.

    Used for the external Wi-Fi: when a client is deleted (here or on the
    router) its entities are removed from Home Assistant as well.
    """
    entities: dict[str, RutxEntity] = {}

    @callback
    def _sync() -> None:
        items = (coordinator.data or {}).get(feed, {})
        new = [factory(coordinator, key) for key in items if key not in entities]
        for entity in new:
            entities[entity._item_id] = entity
        if new:
            add_entities(new)
        registry = er.async_get(coordinator.hass)
        for key in [k for k in entities if k not in items]:
            entity = entities.pop(key)
            if entity.entity_id and registry.async_get(entity.entity_id):
                registry.async_remove(entity.entity_id)

    _sync()
    unload(coordinator.async_add_listener(_sync))
