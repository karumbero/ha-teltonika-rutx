"""Binary sensors for Teltonika RUTX routers."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import RutxConfigEntry
from .coordinator import RutxCoordinator
from .entity import RutxEntity, async_setup_dynamic
from .parsers import flag, txt


@dataclass(frozen=True, kw_only=True)
class RutxBinaryDescription(BinarySensorEntityDescription):
    """Binary sensor bound to one item of a feed."""

    feed: str
    value_fn: Callable[[dict[str, Any]], bool | None]
    item_filter: Callable[[dict[str, Any]], bool] | None = None


def _iface_up(item: dict[str, Any]) -> bool:
    # Interfaces that are down often omit "up" altogether: that means "off".
    up = flag(item.get("up"))
    if up is None:
        up = flag(item.get("is_up"))
    return bool(up)


def _wifi_up(item: dict[str, Any]) -> bool:
    return bool(flag(item.get("up")))


BINARY_SENSORS: tuple[RutxBinaryDescription, ...] = (
    RutxBinaryDescription(feed="modems", key="modem_connected", translation_key="modem_connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        value_fn=lambda i: (txt(i.get("data_conn_state")) or txt(i.get("state")) or "").lower() == "connected"
        if (i.get("data_conn_state") or i.get("state")) is not None else None),
    RutxBinaryDescription(feed="modems", key="modem_sim_inserted", translation_key="modem_sim_inserted",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda i: (txt(i.get("simstate")) or "").lower() == "inserted"
        if i.get("simstate") is not None else None),
    RutxBinaryDescription(feed="interfaces", key="iface_up", translation_key="iface_up",
        device_class=BinarySensorDeviceClass.CONNECTIVITY, value_fn=_iface_up),
    RutxBinaryDescription(feed="wireless", key="wifi_up", translation_key="wifi_up",
        device_class=BinarySensorDeviceClass.RUNNING, value_fn=_wifi_up),
    RutxBinaryDescription(feed="io", key="io_state", translation_key="io_state",
        value_fn=lambda i: flag(i.get("value"))),
    RutxBinaryDescription(feed="tailscale", key="tailscale_running", translation_key="tailscale_running",
        device_class=BinarySensorDeviceClass.RUNNING, value_fn=lambda i: flag(i.get("status"))),
    RutxBinaryDescription(feed="wireguard", key="wireguard_enabled", translation_key="wireguard_enabled",
        entity_category=EntityCategory.DIAGNOSTIC, value_fn=lambda i: flag(i.get("enabled"))),
    RutxBinaryDescription(feed="modems", key="modem_volte", translation_key="modem_volte",
        entity_category=EntityCategory.DIAGNOSTIC, entity_registry_enabled_default=False,
        value_fn=lambda i: flag(i.get("volte"))),
    RutxBinaryDescription(feed="wireless_devices", key="radio_up", translation_key="radio_up",
        device_class=BinarySensorDeviceClass.RUNNING, value_fn=lambda i: bool(flag(i.get("up")))),
    RutxBinaryDescription(feed="hotspot", key="hotspot_enabled", translation_key="hotspot_enabled",
        entity_category=EntityCategory.DIAGNOSTIC, entity_registry_enabled_default=False,
        value_fn=lambda i: flag(i.get("enabled"))),
    RutxBinaryDescription(feed="data_limit", key="data_limit_enabled", translation_key="data_limit_enabled",
        entity_category=EntityCategory.DIAGNOSTIC, entity_registry_enabled_default=False,
        value_fn=lambda i: flag(i.get("enabled"))),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: RutxConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_setup_dynamic(
        entry.runtime_data,
        async_add_entities,
        BINARY_SENSORS,
        lambda coord, desc, item_id: RutxBinarySensor(coord, desc, item_id),
        entry.async_on_unload,
    )


class RutxBinarySensor(RutxEntity, BinarySensorEntity):
    """A binary sensor reading one field of one feed item."""

    entity_description: RutxBinaryDescription
    _entity_domain = "binary_sensor"

    def __init__(self, coordinator: RutxCoordinator, description: RutxBinaryDescription, item_id: str) -> None:
        super().__init__(coordinator, description, description.feed, item_id)

    @property
    def is_on(self) -> bool | None:
        item = self._item
        return None if item is None else self.entity_description.value_fn(item)
