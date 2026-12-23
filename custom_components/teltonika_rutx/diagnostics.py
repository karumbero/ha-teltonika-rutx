"""Diagnostics download: lets other users report their router's responses."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from . import RutxConfigEntry
from .parsers import redact


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: RutxConfigEntry
) -> dict[str, Any]:
    coordinator = entry.runtime_data
    return {
        "entry": redact(dict(entry.data)),
        "options": redact(dict(entry.options)),
        "device": redact(coordinator.device),
        "unavailable_feeds": coordinator.unavailable_feeds,
        "last_errors": coordinator.last_errors,
        "data": redact(coordinator.data),
    }
