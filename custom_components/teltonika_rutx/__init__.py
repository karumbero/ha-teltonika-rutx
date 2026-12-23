"""Teltonika RUTX router integration (local polling; read-only unless allowed)."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
    Platform,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import RutxAuthError, RutxClient, RutxError
from .const import (
    CONF_ALLOW_WRITE,
    CONF_USE_HTTPS,
    CONF_WRITE_PASSWORD,
    CONF_WRITE_USERNAME,
    DEFAULT_SCAN_INTERVAL,
)
from .coordinator import RutxCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.DEVICE_TRACKER]
WRITE_PLATFORMS = [Platform.SWITCH, Platform.BUTTON, Platform.SELECT, Platform.TEXT]

type RutxConfigEntry = ConfigEntry[RutxCoordinator]

_RETIRED = ("_device_main_wifi_external", "_device_main_wifi_priority", "_device_main_wifi_forget")


async def async_setup_entry(hass: HomeAssistant, entry: RutxConfigEntry) -> bool:
    """Set up from a config entry."""
    session = async_get_clientsession(hass, verify_ssl=entry.data.get(CONF_VERIFY_SSL, False))
    client = RutxClient(
        session,
        entry.data[CONF_HOST],
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
        use_https=entry.data.get(CONF_USE_HTTPS, True),
    )
    try:
        await client.login()
    except RutxAuthError as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    except RutxError as err:
        raise ConfigEntryNotReady(f"Cannot connect to router: {err}") from err

    write_client = None
    if entry.options.get(CONF_ALLOW_WRITE):
        write_client = RutxClient(
            session,
            entry.data[CONF_HOST],
            entry.options[CONF_WRITE_USERNAME],
            entry.options[CONF_WRITE_PASSWORD],
            use_https=entry.data.get(CONF_USE_HTTPS, True),
        )

    coordinator = RutxCoordinator(
        hass,
        entry,
        client,
        entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
        write_client,
    )
    await coordinator.async_load_device()
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    registry = er.async_get(hass)
    for item in er.async_entries_for_config_entry(registry, entry.entry_id):
        if write_client is None and item.domain in WRITE_PLATFORMS:
            # Writing is off: drop the controls it may have created.
            registry.async_remove(item.entity_id)
        elif item.unique_id.endswith(_RETIRED):
            # 0.5.x controls replaced in 0.6.0 (priority set on connect, one button per SSID).
            registry.async_remove(item.entity_id)
    await hass.config_entries.async_forward_entry_setups(entry, _platforms(coordinator))
    return True


def _platforms(coordinator: RutxCoordinator) -> list[Platform]:
    return [*PLATFORMS, *WRITE_PLATFORMS] if coordinator.write_client else PLATFORMS


async def _async_reload(hass: HomeAssistant, entry: RutxConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: RutxConfigEntry) -> bool:
    """Unload and free the router's API session."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, _platforms(entry.runtime_data))
    if unloaded:
        await entry.runtime_data.client.logout()
    return unloaded
