"""Pure helpers to turn RutOS responses into predictable structures.

No Home Assistant imports: unit-testable with saved responses.
Every feed is normalised to ``{item_id: item_dict}`` so entities can be
created generically; singletons use the id ``main``.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

MAIN = "main"
_NA = {"", "n/a", "na", "-", "none", "null"}


def num(value: Any) -> int | float | None:
    """Tolerant number: RutOS returns numbers as strings, or 'N/A'."""
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        text = value.strip()
        if text.lower() in _NA:
            return None
        try:
            number = float(text)
        except ValueError:
            return None
        return int(number) if number.is_integer() and "." not in text else number
    return None


def txt(value: Any) -> str | None:
    """Tolerant text: None for missing / N/A."""
    if value is None or isinstance(value, (dict, list)):
        return None
    text = str(value).strip()
    return None if text.lower() in _NA else text


def flag(value: Any) -> bool | None:
    """Tolerant boolean ('1', 1, True, 'true'...)."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("1", "true", "yes", "on", "enabled", "up"):
            return True
        if text in ("0", "false", "no", "off", "disabled", "down"):
            return False
    return None


def _by_key(items: Any, *keys: str) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    if not isinstance(items, list):
        return out
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        ident = next((txt(item.get(k)) for k in keys if txt(item.get(k))), None)
        out[ident or str(index)] = item
    return out


def normalize(feed: str, data: Any) -> dict[str, dict[str, Any]]:
    """Normalise one feed's ``data`` payload to ``{item_id: item}``."""
    if data is None:
        return {}
    if feed == "modems":
        return _by_key(data, "id", "name")
    if feed == "interfaces":
        items = _by_key(data, "id", "name", "interface")
        return {k: v for k, v in items.items() if v.get("proto") != "loopback" and k != "loopback"
                and txt(v.get("l3_device")) != "lo"}
    if feed == "wireless":
        return _by_key(data, "ifname", "name")
    if feed in ("io", "wireguard", "wireless_devices", "data_limit"):
        return _by_key(data, "id", "name")
    if feed == "failover":
        if isinstance(data, dict):
            return {str(k): v for k, v in data.items() if isinstance(v, dict)}
        return {}
    if feed == "dhcp":
        leases = [x for x in data if isinstance(x, dict)] if isinstance(data, list) else []
        return {MAIN: {"count": len(leases), "leases": leases}}
    if feed == "tailscale":
        if isinstance(data, list):
            data = data[0] if data and isinstance(data[0], dict) else {}
        return {MAIN: data} if isinstance(data, dict) and data else {}
    # usage, gps, device...: a single dict
    return {MAIN: data} if isinstance(data, dict) and data else {}


# --- field helpers used by entity descriptions -----------------------------

def first_ipv4(item: dict[str, Any]) -> str | None:
    addrs = item.get("ipv4-address")
    if isinstance(addrs, list) and addrs and isinstance(addrs[0], dict):
        return txt(addrs[0].get("address"))
    ipaddrs = item.get("ipaddrs")
    if isinstance(ipaddrs, list) and ipaddrs:
        return txt(ipaddrs[0]) if not isinstance(ipaddrs[0], dict) else txt(ipaddrs[0].get("address"))
    return None


def cell(item: dict[str, Any], key: str) -> Any:
    """Field of the primary cell in a modem's ``cell_info``."""
    cells = item.get("cell_info")
    if isinstance(cells, list) and cells and isinstance(cells[0], dict):
        return cells[0].get(key)
    return None


def carrier_aggregation(item: dict[str, Any]) -> list[dict[str, Any]]:
    bands = item.get("ca_signal")
    return [b for b in bands if isinstance(b, dict)] if isinstance(bands, list) else []


def airtime(item: dict[str, Any], key: str) -> Any:
    at = item.get("airtime")
    return at.get(key) if isinstance(at, dict) else None


def usage_totals(rows: Any) -> dict[str, Any] | None:
    """Sum ``[[timestamp, rx_bytes, tx_bytes], ...]`` (one row per bucket)."""
    if not isinstance(rows, list):
        return None
    rx = tx = 0.0
    seen = 0
    last = None
    for row in rows:
        if isinstance(row, (list, tuple)) and len(row) >= 3:
            r, t = num(row[1]), num(row[2])
            if r is None or t is None:
                continue
            rx += r
            tx += t
            seen += 1
            last = row[0]
    if not seen:
        return None
    return {"rx": rx, "tx": tx, "buckets": seen, "last_bucket": last}


def first_of(item: dict[str, Any], key: str) -> str | None:
    """First element of a list field (or the value itself if it is not a list)."""
    value = item.get(key)
    if isinstance(value, list):
        value = value[0] if value else None
    return txt(value)


def epoch(value: Any) -> datetime | None:
    """Unix timestamp (seconds) to an aware UTC datetime."""
    number = num(value)
    if number is None or number <= 0:
        return None
    try:
        return datetime.fromtimestamp(number, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def nested(item: dict[str, Any], *keys: str) -> Any:
    cur: Any = item
    for key in keys:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
    return cur


def _slug(text: str) -> str:
    """Home Assistant style slug: lower case, letters/digits, single underscores."""
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


# Key prefix dropped from entity ids (the item name already says it).
_KEY_PREFIX = {
    "modems": "modem_",
    "interfaces": "iface_",
    "wireless": "wifi_",
    "wireless_devices": "radio_",
    "failover": "failover_",
    "io": "io_",
    "wireguard": "wireguard_",
    "data_limit": "data_limit_",
    "data_usage": "usage_",
}


def build_entity_id(domain: str, device: str, feed: str, item_label: str, item_id: str, key: str) -> str:
    """Same naming on every entity: <domain>.<device>_<item>_<what>, language independent."""
    prefix = _KEY_PREFIX.get(feed, "")
    what = key[len(prefix):] if prefix and key.startswith(prefix) else key
    parts = [device]
    if item_id != MAIN:
        parts.append(item_label)
    parts.append(what)
    return f"{domain}.{_slug('_'.join(parts))}"


# --- diagnostics redaction --------------------------------------------------

_SENSITIVE_KEY = re.compile(
    r"pass|secret|private|preshared|psk|token|key|auth|serial|imei|imsi|iccid|phone|"
    r"mac|ssid|bssid|lat|lon|hostname|email|user|uuid|endpoint|address|ipaddr|"
    r"gwaddr|dnsaddrs|dns-server|sms_center|assoclist|url|^ip$", re.I)
_MAC = re.compile(r"\b(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}\b")
_IPV4 = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
_LONGNUM = re.compile(r"\b\d{13,22}\b")


def redact(obj: Any, key: str = "") -> Any:
    """Strip personal data from any structure (for diagnostics)."""
    if isinstance(obj, dict):
        return {_redact_text(str(k)): redact(v, str(k)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(v, key) for v in obj]
    if key and _SENSITIVE_KEY.search(key) and obj not in (None, "", True, False):
        return "**REDACTED**"
    if isinstance(obj, str):
        return _redact_text(obj)
    return obj


def _redact_text(text: str) -> str:
    text = _MAC.sub("XX:XX:XX:XX:XX:XX", text)
    text = _IPV4.sub("x.x.x.x", text)
    return _LONGNUM.sub("<num>", text)
