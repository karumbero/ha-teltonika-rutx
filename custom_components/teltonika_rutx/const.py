"""Constants for the Teltonika RUTX integration."""

from __future__ import annotations

DOMAIN = "teltonika_rutx"

CONF_USE_HTTPS = "use_https"

DEFAULT_SCAN_INTERVAL = 30  # seconds
MIN_SCAN_INTERVAL = 10
MAX_SCAN_INTERVAL = 600

# Data feeds polled every cycle: feed key -> API path (under /api/).
# Each feed is independent: if the router does not offer one (404/403) it is
# skipped and the rest keep working. Order matters only for log readability.
FEEDS: dict[str, str] = {
    "modems": "modems/status",
    "usage": "system/device/usage/status",
    "interfaces": "interfaces/status",
    "wireless": "wireless/interfaces/status",
    "failover": "failover/status",
    "gps": "gps/position/status",
    "io": "io/status",
    "tailscale": "tailscale/status",
    "dhcp": "dhcp/leases/ipv4/status",
    "wireguard": "wireguard/config",
    "wireless_devices": "wireless/devices/status",
    "hotspot": "hotspot/status",
    "data_limit": "data_limit/status",
}

DEVICE_PATH = "system/device/status"

# HTTP statuses that mean "this endpoint is not available for this router/user".
UNAVAILABLE_STATUSES = (403, 404)

# Mobile data usage: /api/data_usage/<period>/modem/<modem>/sim/<n>/status
DATA_USAGE_PERIODS = ("day", "week", "month")
DATA_USAGE_PATH = "data_usage/{period}/modem/{modem}/sim/{sim}/status"
