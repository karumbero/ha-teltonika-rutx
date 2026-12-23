"""Switches: only loaded when the user allows writing."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import RutxConfigEntry
from .api import RutxError
from .const import MOBILE_SET_PATH, WIFI_SET_PATH
from .coordinator import RutxCoordinator
from .entity import RutxEntity, async_setup_dynamic
from .parsers import flag


@dataclass(frozen=True, kw_only=True)
class RutxSwitchDescription(SwitchEntityDescription):
    """Switch bound to one item of a feed."""

    feed: str
    value_fn: Callable[[dict[str, Any]], bool | None]
    item_filter: Callable[[dict[str, Any]], bool] | None = None
    method: str
    path: str
    field: str


SWITCHES: tuple[RutxSwitchDescription, ...] = (
    # Access points only: turning off a Wi-Fi client could cut the internet link.
    RutxSwitchDescription(feed="wifi_config", key="wifi_enabled", translation_key="wifi_enabled",
        value_fn=lambda i: flag(i.get("enabled")), item_filter=lambda i: i.get("mode") == "ap",
        method="PUT", path=WIFI_SET_PATH, field="enabled"),
    RutxSwitchDescription(feed="mobile_data", key="mobile_data", translation_key="mobile_data",
        value_fn=lambda i: flag(i.get("enabled")), method="PUT", path=MOBILE_SET_PATH, field="enabled"),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: RutxConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_setup_dynamic(
        entry.runtime_data,
        async_add_entities,
        SWITCHES,
        lambda coord, desc, item_id: _CLASSES.get(desc.key, RutxSwitch)(coord, desc, item_id),
        entry.async_on_unload,
    )


class RutxSwitch(RutxEntity, SwitchEntity):
    """Changes one field on the router with the write user."""

    entity_description: RutxSwitchDescription
    _entity_domain = "switch"

    def __init__(self, coordinator: RutxCoordinator, description: RutxSwitchDescription, item_id: str) -> None:
        super().__init__(coordinator, description, description.feed, item_id)

    @property
    def is_on(self) -> bool | None:
        item = self._item
        return None if item is None else self.entity_description.value_fn(item)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_set("1")

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_set("0")

    def _targets(self) -> list[str]:
        return [self._item_id]

    async def _async_set(self, value: str) -> None:
        desc = self.entity_description
        client = self.coordinator.write_client
        assert client is not None
        try:
            for target in self._targets():
                await client.write(desc.method, desc.path.format(item=target), {desc.field: value})
        except RutxError as err:
            raise HomeAssistantError(f"The router rejected the change: {err}") from err
        await self.coordinator.async_request_refresh()


class RutxMobileDataSwitch(RutxSwitch):
    """Mobile data of whichever SIM is in use; the name says which one."""

    @property
    def name(self) -> str:
        base = "Datos móviles" if self.hass.config.language == "es" else "Mobile data"
        item = self._item
        return base if item is None else f"{base} SIM {item['sim']}"

    def _targets(self) -> list[str]:
        item = self._item
        return [] if item is None else item["interfaces"]


_CLASSES: dict[str, type[RutxSwitch]] = {"mobile_data": RutxMobileDataSwitch}
