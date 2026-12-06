"""Teltonika RUTX router integration (read-only, local polling)."""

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
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import RutxAuthError, RutxClient, RutxError
from .const import CONF_USE_HTTPS, DEFAULT_SCAN_INTERVAL
from .coordinator import RutxCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.DEVICE_TRACKER]

type RutxConfigEntry = ConfigEntry[RutxCoordinator]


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

    coordinator = RutxCoordinator(
        hass,
        entry,
        client,
        entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
    )
    await coordinator.async_load_device()
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_reload(hass: HomeAssistant, entry: RutxConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: RutxConfigEntry) -> bool:
    """Unload and free the router's API session."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.client.logout()
    return unloaded
