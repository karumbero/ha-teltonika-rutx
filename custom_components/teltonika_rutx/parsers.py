"""Pure helpers to turn RutOS responses into predictable structures.

No Home Assistant imports: unit-testable with saved responses.
Every feed is normalised to ``{item_id: item_dict}`` so entities can be
created generically; singletons use the id ``main``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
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
    if feed in ("failover_config", "io", "wireguard", "wireless_devices", "data_limit"):
        return _by_key(data, "id", "name")
    if feed == "wifi_config":
        # Keep only what the switch needs: the rest of the config is private.
        return {k: {f: v[f] for f in ("id", "enabled", "mode", "device", "ssid", "network") if f in v}
                for k, v in _by_key(data, "id").items()}
    if feed == "mobile_config":
        # Every way out to the internet (needed to order them); only these fields.
        return {k: {f: v[f] for f in ("id", "name", "enabled", "proto", "modem", "sim", "metric", "area_type")
                    if f in v}
                for k, v in _by_key(data, "id").items()
                if v.get("proto") == "wwan" or v.get("area_type") == "wan"}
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


def routes_everything(peers: Any) -> bool:
    """True if a WireGuard peer takes all the traffic (a VPN way out, not a server or a site link)."""
    for peer in peers if isinstance(peers, list) else []:
        if not isinstance(peer, dict) or not flag(peer.get("route_allowed_ips")):
            continue
        allowed = peer.get("allowed_ips")
        if "0.0.0.0/0" in (allowed if isinstance(allowed, list) else [allowed]):
            return True
    return False


def vpn_active(config: dict[str, dict[str, Any]], tunnels: Iterable[str]) -> list[str]:
    """The VPN tunnels that are enabled now."""
    return [k for k in tunnels if flag(config.get(k, {}).get("enabled"))]


def vpn_answers(interfaces: dict[str, dict[str, Any]], tunnel: str) -> bool:
    """WireGuard is "up" even with no server: only received bytes prove that it answers."""
    return (num(interfaces.get(tunnel, {}).get("rx_bytes")) or 0) > 0


def mobile_data(config: dict[str, dict[str, Any]], modems: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """One item per modem: the mobile interfaces of the SIM in use."""
    out: dict[str, dict[str, Any]] = {}
    for modem_id, modem in modems.items():
        sim = num(modem.get("active_sim"))
        used = {k: v for k, v in config.items() if v.get("modem") == modem_id and num(v.get("sim")) == sim}
        if sim is None or not used:
            continue
        key = MAIN if len(modems) == 1 else modem_id
        out[key] = {"sim": sim, "interfaces": list(used),
                    "enabled": any(flag(v.get("enabled")) for v in used.values())}
    return out


def band_of(freq: int | float) -> str:
    return "2.4G" if freq < 3000 else "5G" if freq < 5925 else "6G"


def scan_encryption(info: Any) -> str | None:
    """RutOS encryption id for a scanned network; None if unsupported (802.1X, WEP)."""
    info = info if isinstance(info, dict) else {}
    auth = info.get("authentication") or []
    wpa = info.get("wpa") or []
    if "802.1x" in auth or info.get("wep"):
        return None
    if "psk" in auth or "sae" in auth:
        if 1 in wpa:
            return "psk-mixed" if 2 in wpa else "psk"
        if 2 in wpa:
            return "sae-mixed" if 3 in wpa else "psk2"
        return "sae"
    return "owe" if "owe" in auth else "none"


def scan_choices(results: dict[str, Any], radios: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """``{label: network}`` from each radio's scan, strongest first, no hidden ones."""
    found: dict[str, dict[str, Any]] = {}
    for radio, rows in results.items():
        freq = num(radios.get(radio, {}).get("frequency"))
        band = band_of(freq) if freq is not None else radio
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict) or not txt(row.get("ssid")):
                continue
            encryption = scan_encryption(row.get("encryption"))
            if encryption is None:
                continue
            label = f"{row['ssid']} ({band})"
            signal = num(row.get("signal"))
            signal = -999 if signal is None else signal
            if label not in found or signal > found[label]["signal"]:
                found[label] = {"ssid": row["ssid"], "radio": radio, "band": band,
                                "encryption": encryption, "signal": signal}
    return dict(sorted(found.items(), key=lambda kv: -kv[1]["signal"]))


def wifi_clients(config: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """External Wi-Fi clients (router in ``sta`` mode); the router allows one per radio."""
    return {k: v for k, v in config.items() if v.get("mode") == "sta"}


def new_network_name(config: dict[str, dict[str, Any]], interfaces: dict[str, dict[str, Any]]) -> str:
    """A network name nobody uses yet (the router picks the id itself, e.g. ``wan2``)."""
    used = {item.get("network") for item in config.values()}
    used |= set(interfaces) | {item.get("name") for item in interfaces.values()}
    index = 0
    while f"wifi{index}" in used:
        index += 1
    return f"wifi{index}"


def join_body(network: dict[str, Any], password: str, network_name: str) -> dict[str, Any]:
    """New client. Naming its network makes the router create the WAN for it at once."""
    data: dict[str, Any] = {"enabled": "1", "mode": "sta", "ssid": network["ssid"], "bssid": "",
                            "encryption": network["encryption"], "device": [network["radio"]],
                            "network": network_name}
    if network["encryption"] not in ("none", "owe"):
        data["key"] = password
    return data


def _plain_ip(value: str | None) -> str | None:
    return value.split("/")[0] if value else None


WPA_CONNECTING = ("AUTHENTICATING", "ASSOCIATING", "ASSOCIATED", "4WAY_HANDSHAKE", "GROUP_HANDSHAKE")


def sta_status(wireless: dict[str, dict[str, Any]], client_id: str) -> dict[str, Any]:
    """Radio status of one client (matched by its config id)."""
    return next((w for w in wireless.values()
                 if w.get("mode") == "sta" and str(w.get("id")) == str(client_id)), {})


def external_wifi(
    config: dict[str, dict[str, Any]],
    wireless: dict[str, dict[str, Any]],
    interfaces: dict[str, dict[str, Any]],
    wan_config: dict[str, dict[str, Any]],
    radios: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """One item per external Wi-Fi: SSID, band, link state, signal, IP and its WAN."""
    out: dict[str, dict[str, Any]] = {}
    for cid, item in wifi_clients(config).items():
        network = txt(item.get("network"))
        wan = iface_id(wan_config, network) or iface_id(interfaces, network)
        status = interfaces.get(wan or "", {})
        radio_status = sta_status(wireless, cid)
        wpa = txt(radio_status.get("wpa_state"))
        ip = _plain_ip(first_ipv4(status))
        up = bool(flag(status.get("up", status.get("is_up"))))
        if wpa == "COMPLETED" and up and ip:
            state = "connected"
        elif wpa == "COMPLETED" or wpa in WPA_CONNECTING:
            state = "connecting"
        else:
            state = "disconnected"
        radio = first_of(item, "device")
        freq = num(radios.get(radio or "", {}).get("frequency"))
        signal = num(radio_status.get("signal"))
        out[f"{cid}_{network or 'none'}"] = {
            "id": cid,
            "ssid": txt(item.get("ssid")) or "",
            "radio": radio,
            "band": band_of(freq) if freq is not None else radio,
            "network": network,
            "wan": wan,
            "state": state,
            "wpa_state": wpa,
            "signal": signal if signal else None,
            "ip": ip,
            "metric": num(wan_config.get(wan or "", {}).get("metric")),
        }
    return out


def internet_exit(
    wan_config: dict[str, dict[str, Any]],
    interfaces: dict[str, dict[str, Any]],
    external: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Which connection carries the traffic: the active WAN with the lowest metric."""
    by_wan = {v["wan"]: v for v in external.values() if v.get("wan")}
    for ident in sorted(wan_config, key=lambda k: _metric(wan_config[k])):
        item = wan_config[ident]
        if item.get("proto") == "dhcpv6" or not flag(item.get("enabled", "1")):
            continue
        status = interfaces.get(ident, {})
        if not (flag(status.get("up", status.get("is_up"))) and first_ipv4(status)):
            continue
        if ident in by_wan:
            label = f"Wi-Fi externo ({by_wan[ident]['ssid']})"
        elif item.get("proto") == "wwan":
            label = f"SIM {item.get('sim')}" if item.get("sim") else "Datos móviles"
        else:
            label = "Cable" if ident == "wan" else ident
        return {"label": label, "wan": ident, "metric": num(item.get("metric")),
                "ip": _plain_ip(first_ipv4(status))}
    return {"label": "Sin conexión", "wan": None, "metric": None, "ip": None}


def _metric(item: dict[str, Any]) -> float:
    value = num(item.get("metric"))
    return 999 if value is None else value


def priority_metrics(
    config: dict[str, dict[str, Any]], network: str, wifi_first: bool, others: tuple[str, ...] = ()
) -> dict[str, str]:
    """New metrics (only those that change): cable, then Wi-Fi and mobile in the chosen order.

    ``others`` are the networks of other external Wi-Fi clients: they go last, not as cable.
    """
    order = sorted(config, key=lambda k: _metric(config[k]))
    mobile = [k for k in order if config[k].get("proto") == "wwan"]
    spare = [k for k in order if k in others and k != network and k not in mobile]
    wired = [k for k in order if k != network and k not in mobile and k not in spare]
    ranked = wired + ([network, *mobile] if wifi_first else [*mobile, network]) + spare
    return {k: str(i) for i, k in enumerate(ranked, 1)
            if k in config and num(config[k].get("metric")) != i}


def iface_id(config: dict[str, dict[str, Any]], network: str | None) -> str | None:
    """Id of a network given its id or its name.

    The router names the network of a new Wi-Fi client after the client (``wifi0``)
    but gives it another id (``wan1``); the client refers to it by name.
    """
    if not network:
        return None
    if network in config:
        return network
    return next((k for k, v in config.items() if v.get("name") == network), None)


def wifi_names(config: dict[str, dict[str, Any]], radios: dict[str, dict[str, Any]]) -> None:
    """Name each access point after its band (2.4G, 5G), numbering repeats."""
    seen: dict[str, int] = {}
    for item in config.values():
        radio = first_of(item, "device")
        freq = num(radios.get(radio or "", {}).get("frequency"))
        if freq is None:
            band = radio or str(item.get("id"))
        else:
            band = band_of(freq)
        if item.get("mode") != "ap":
            continue
        seen[band] = seen.get(band, 0) + 1
        item["name"] = band if seen[band] == 1 else f"{band} {seen[band]}"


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
    r"gwaddr|dnsaddrs|dns-server|sms_center|assoclist|url|^ip$|^label$", re.I)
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
