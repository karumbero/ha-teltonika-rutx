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

# Optional write access (off by default), with its own RutOS user.
CONF_ALLOW_WRITE = "allow_write"
CONF_WRITE_USERNAME = "write_username"
CONF_WRITE_PASSWORD = "write_password"

# Polled (with the read-only user) only when writing is allowed.
WRITE_FEEDS: dict[str, str] = {
    "wifi_config": "wireless/interfaces/config",
    "mobile_config": "interfaces/config",
}

# Write routes, as used by the RutOS 7.26.4 web UI. Bodies are sent as {"data": ...}.
WIFI_SET_PATH = "wireless/interfaces/config/{item}"  # PUT {"enabled": "0"|"1"}
MOBILE_SET_PATH = "interfaces/config/{item}"  # PUT {"enabled": "0"|"1"}
SWITCH_SIM_PATH = "modems/{item}/actions/switch_sim"  # POST, no body
WIFI_SCAN_PATH = "wireless/actions/scan"  # POST {"device": radio}
WIFI_ADD_PATH = "wireless/interfaces/config"  # POST a client; with "network" the router adds its WAN
WIFI_CONNECT_TIMEOUT = 180  # seconds to wait for an external Wi-Fi to get an IP
WIFI_WEAK_SIGNAL = -80  # dBm: below this the link will be slow
SCAN_BUSY_CODES = (6, 8)
WIREGUARD_PEERS_PATH = "wireguard/{item}/peers/config"
WIREGUARD_SET_PATH = "wireguard/config/{item}"  # PUT {"enabled": "0"|"1"}
VPN_CONNECT_TIMEOUT = 60  # seconds for the VPN to answer before it is turned off again
