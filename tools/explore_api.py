#!/usr/bin/env python3
"""Exploración de SOLO LECTURA de la API de un router Teltonika (RutOS).

- Un único login (POST /login, imprescindible) y logout al final.
- Después solo peticiones GET a rutas candidatas.
- Guarda las respuestas depuradas (sin claves, MAC, IMEI, IP públicas...) en ./exploracion/
- La contraseña se pide con getpass (o RUTX_PASS); nunca se imprime ni se guarda.

Uso:  python3 tools/explore_api.py
"""
import getpass
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HOST = os.environ.get("RUTX_HOST", "192.168.10.1")
USER = os.environ.get("RUTX_USER", "tempuser")
TIMEOUT = 15
OUT = Path(__file__).resolve().parent.parent / "exploracion"

# Rutas candidatas (solo GET). Las inexistentes darán 404 y se anotan.
PATHS = [
    "system/device/status", "system/device/info", "system/device/usage/status",
    "system/device/usage", "system/info", "system/time", "system/uptime",
    "modems/status", "modems/config", "modems/get_status",
    "interfaces/status", "interfaces/config", "network/interfaces/status",
    "network/interfaces/config", "network/wan/status", "network/wan/config",
    "failover/status", "failover/config",
    "wireguard/config", "wireguard/status", "vpn/wireguard/config",
    "vpn/wireguard/status", "vpn/wireguard/instances/config",
    "vpn/wireguard/instances/status", "vpn/wireguard/peers/config",
    "vpn/status", "openvpn/status", "tailscale/config", "tailscale/status",
    "wireless/interfaces/status", "wireless/interfaces/config",
    "wireless/devices/status", "wireless/devices/config", "wireless/clients/status",
    "dhcp/leases/ipv4/status", "dhcp/leases/status", "dhcp/servers/ipv4/config",
    "gps/status", "gps/position/status", "gps/config",
    "io/status", "io/inputs/status", "io/pins/status",
    "data_limit/status", "data_limit/config", "mobile_usage/status",
    "mdcollect/status", "network/routes/status", "network/routes/ipv4/status",
    "network/routing/rules/config", "network/pbr/config", "network/rules/config",
    "firewall/rules/config", "firewall/zones/config", "firewall/port_forwards/config",
    "network/lan/status", "network/firewall/status", "ip_blocks/status",
    "ntp/status", "events_log/status", "sms_utilities/messages/status",
    "ping_reboot/config", "dynamic_dns/status", "mqtt/config", "modbus/config",
    "snmp/config", "package_manager/status", "network/devices/status",
    "network/devices/config", "hotspot/status", "mwan3/status",
    "ethernet/status", "network/ethernet/status", "switch/status",
    "mobile_usage/config", "modems/usage/status", "modems/data_usage/status", "modems/usage",
    "mobile_data_usage/status", "mdcollect/config", "modems/mobile_usage/status",
    "data_limit/usage/status", "sim_switch/status", "ntp/config", "system/time/status",
]

SECRET_KEY = re.compile(
    r"pass|secret|private|preshared|psk|token|key|auth|cookie|serial|imei|imsi|iccid|"
    r"phone|number|mac|ssid|bssid|lat|lon|hostname|email|username|user$|uuid|sn$|"
    r"endpoint|public_ip|ip_addr|wan_ip|address", re.I)
KEEP_KEYS = re.compile(r"^(enabled|error|code|success|id|name|type|state|status|proto|"
                       r"metric|mtu|disabled|section|source|rssi|rsrp|rsrq|sinr|"
                       r"operator|conntype|temperature|sim_state)$", re.I)
RE_MAC = re.compile(r"\b([0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}\b")
RE_IPV4 = re.compile(r"\b(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})\b")
RE_IPV6 = re.compile(r"\b([0-9a-fA-F]{0,4}:){3,7}[0-9a-fA-F]{0,4}\b")
RE_LONGNUM = re.compile(r"\b\d{13,22}\b")
RE_B64KEY = re.compile(r"\b[A-Za-z0-9+/]{42,44}=\b")


def _private(m):
    a, b = int(m.group(1)), int(m.group(2))
    if a == 10 or (a == 192 and b == 168) or (a == 172 and 16 <= b <= 31) or a in (0, 127):
        return m.group(0)
    if a == 100 and 64 <= b <= 127:  # CGNAT / Tailscale
        return m.group(0)
    return "x.x.x.x"


def scrub_str(s):
    s = RE_MAC.sub("XX:XX:XX:XX:XX:XX", s)
    s = RE_B64KEY.sub("<clave>", s)
    s = RE_IPV4.sub(_private, s)
    s = RE_IPV6.sub("<ipv6>", s)
    return RE_LONGNUM.sub("<num>", s)


def scrub(obj, key=""):
    if isinstance(obj, dict):
        return {scrub_str(k): scrub(v, k) for k, v in obj.items()}
    if isinstance(obj, list):
        return [scrub(v, key) for v in obj]
    if isinstance(obj, str):
        if key and SECRET_KEY.search(key) and not KEEP_KEYS.match(key):
            return "<redactado>"
        return scrub_str(obj)
    if isinstance(obj, (int, float)) and key and re.search(r"lat|lon", key, re.I):
        return "<redactado>"
    return obj


def main():
    pw = os.environ.get("RUTX_PASS") or getpass.getpass(f"Contraseña de {USER}@{HOST}: ")
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # certificado autofirmado del router
    base = f"https://{HOST}/api"

    def call(method, path, body=None, token=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(f"{base}/{path}", data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req, context=ctx, timeout=TIMEOUT) as r:
                raw = r.read().decode(errors="replace")
                code = r.status
        except urllib.error.HTTPError as e:
            raw, code = e.read().decode(errors="replace"), e.code
        try:
            return code, json.loads(raw)
        except ValueError:
            return code, {"_raw": raw[:200]}

    code, res = call("POST", "login", {"username": USER, "password": pw})
    del pw
    if code != 200 or not res.get("success"):
        print(f"Login fallido (HTTP {code}): {scrub(res.get('errors', res))}")
        sys.exit(1)
    token = res["data"]["token"]
    print(f"Login OK (expira en {res['data'].get('expires')} s)\n")

    OUT.mkdir(exist_ok=True)
    summary = []
    try:
        for p in PATHS:
            try:
                code, res = call("GET", p, token=token)
            except Exception as e:  # red, timeout...
                print(f"{p:45} ERROR {type(e).__name__}")
                summary.append((p, "error"))
                continue
            ok = isinstance(res, dict) and res.get("success")
            data = res.get("data") if isinstance(res, dict) else None
            if ok:
                if isinstance(data, list):
                    desc = f"lista[{len(data)}]"
                    if data and isinstance(data[0], dict):
                        desc += " claves: " + ",".join(list(data[0])[:12])
                elif isinstance(data, dict):
                    desc = "claves: " + ",".join(list(data)[:14])
                else:
                    desc = type(data).__name__
                fname = OUT / (p.replace("/", "__") + ".json")
                fname.write_text(json.dumps(scrub(res), indent=2, ensure_ascii=False))
                print(f"{p:45} {code} OK  {desc}")
            else:
                err = ""
                if isinstance(res, dict) and res.get("errors"):
                    e0 = res["errors"][0]
                    err = f"{e0.get('code')} {str(e0.get('error'))[:60]}"
                print(f"{p:45} {code} --  {err}")
            summary.append((p, code, bool(ok)))
            time.sleep(0.15)
    finally:
        call("POST", "logout", token=token)
        print("\nLogout hecho. Respuestas depuradas en:", OUT)


if __name__ == "__main__":
    main()
