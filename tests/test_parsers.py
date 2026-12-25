"""Pruebas de parsers.py con respuestas reales anonimizadas (tests/fixtures/).

Ejecutar:  python3 -I tests/test_parsers.py   (no necesita Home Assistant)
"""
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("parsers", ROOT / "custom_components/teltonika_rutx/parsers.py")
P = importlib.util.module_from_spec(spec)
sys.modules["parsers"] = P
spec.loader.exec_module(P)


def feed(name):
    return json.loads((ROOT / "tests" / "fixtures" / name).read_text())["data"]


def test_num_tolerant():
    assert P.num("72") == 72 and P.num("1.5") == 1.5 and P.num(-61) == -61
    assert P.num("N/A") is None and P.num("") is None and P.num(None) is None and P.num("abc") is None
    assert P.flag("1") is True and P.flag("0") is False and P.flag("N/A") is None


def test_modems():
    m = P.normalize("modems", feed("modems__status.json"))
    assert list(m) == ["3-1"]
    item = m["3-1"]
    assert P.num(item["rsrp"]) == -100 and P.num(item["rxbytes"]) > 0
    assert P.num(P.cell(item, "pcid")) == 418
    assert P.txt(item["lac"]) is None  # 'N/A'
    assert len(P.carrier_aggregation(item)) == 2


def test_interfaces_skip_loopback_and_down_wg():
    i = P.normalize("interfaces", feed("interfaces__status.json"))
    assert "loopback" not in i and "Mull_BCN" in i and "Mull_OSL" in i
    assert i["Mull_BCN"]["up"] is True and i["Mull_OSL"].get("up") is None  # down => sin campo


def test_vpn():
    peer = {"allowed_ips": ["0.0.0.0/0"], "route_allowed_ips": "1"}
    assert P.routes_everything([peer])
    assert not P.routes_everything([{**peer, "route_allowed_ips": "0"}])
    assert not P.routes_everything([{**peer, "allowed_ips": ["10.0.0.0/24"]}])
    assert not P.routes_everything(None) and not P.routes_everything([])
    config = P.normalize("wireguard", feed("wireguard__config.json"))
    assert P.vpn_active(config, ["Mull_BCN", "Mull_OSL"]) == ["Mull_BCN"]
    assert P.vpn_active(config, []) == []
    assert P.vpn_answers({"a": {"rx_bytes": "92"}}, "a")
    assert not P.vpn_answers({"a": {"rx_bytes": 0}}, "a") and not P.vpn_answers({}, "a")


def test_singletons_and_lists():
    assert P.MAIN in P.normalize("usage", feed("system__device__usage__status.json"))
    assert P.normalize("dhcp", feed("dhcp__leases__ipv4__status.json"))[P.MAIN]["count"] == 4
    ts = P.normalize("tailscale", feed("tailscale__status.json"))[P.MAIN]
    assert P.num(ts["peers"]["online"]) == 5
    assert set(P.normalize("io", feed("io__status.json"))) == {"din1", "dout1"}
    assert set(P.normalize("wireguard", feed("wireguard__config.json"))) == {"Mull_BCN", "Mull_OSL"}
    assert "wan" in P.normalize("failover", feed("failover__status.json"))
    assert set(P.normalize("wireless", feed("wireless__interfaces__status.json"))) == {"wlan0-1", "wlan1-2"}


def test_missing_data_is_harmless():
    for f in ("modems", "interfaces", "wireless", "io", "wireguard", "failover", "dhcp", "tailscale", "usage", "gps"):
        assert P.normalize(f, None) == {}
        assert isinstance(P.normalize(f, []), dict) and isinstance(P.normalize(f, {}), dict)


def test_redact_removes_personal_data():
    blob = {k: P.redact(feed(k + ".json")) for k in ("modems__status", "interfaces__status", "gps__position__status",
                                                     "wireless__interfaces__status", "dhcp__leases__ipv4__status")}
    text = json.dumps(blob)
    assert not re.search(r"\b(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b", text.replace("XX:XX:XX:XX:XX:XX", ""))
    assert "192.168." not in text and "Operator" in text  # IP fuera, operador se conserva
    assert P.redact({"latitude": "41.1", "satellites": "5"}) == {"latitude": "**REDACTED**", "satellites": "5"}


def test_entity_ids_are_uniform():
    b = P.build_entity_id
    assert b("sensor", "RUTX11", "modems", "Internal modem", "3-1", "modem_rssi") == "sensor.rutx11_internal_modem_rssi"
    assert b("sensor", "RUTX11", "interfaces", "Mull_BCN", "Mull_BCN", "iface_rx_bytes") == "sensor.rutx11_mull_bcn_rx_bytes"
    assert b("sensor", "RUTX11", "wireless", "wlan0-1", "wlan0-1", "wifi_clients") == "sensor.rutx11_wlan0_1_clients"
    assert b("sensor", "RUTX11", "usage", "main", P.MAIN, "cpu_load_1m") == "sensor.rutx11_cpu_load_1m"
    assert b("device_tracker", "RUTX11", "gps", "", P.MAIN, "location") == "device_tracker.rutx11_location"


def test_new_helpers_and_feeds():
    assert P.first_of({"ip": ["100.1.1.1", "fd7a::1"]}, "ip") == "100.1.1.1"
    assert P.first_of({"ip": "N/A"}, "ip") is None
    assert P.epoch("1796566583").year == 2026 and P.epoch("0") is None and P.epoch("N/A") is None
    radios = P.normalize("wireless_devices", feed("wireless__devices__status.json"))
    assert "radio0" in radios and P.num(radios["radio0"]["frequency"]) > 2000
    limits = P.normalize("data_limit", feed("data_limit__status.json"))
    assert "mob1s1a1" in limits
    assert P.normalize("hotspot", feed("hotspot__status.json"))[P.MAIN]["enabled"] == "0"
    ts = P.normalize("tailscale", feed("tailscale__status.json"))[P.MAIN]
    assert P.first_of(ts, "ip").startswith("100.")


def test_usage_totals():
    rows = [[1, 10, 1], [2, 20, 2], ["x"], [3, "N/A", 1]]
    u = P.usage_totals(rows)
    assert u["rx"] == 30 and u["tx"] == 3 and u["buckets"] == 2 and u["last_bucket"] == 2
    assert P.usage_totals([]) is None and P.usage_totals(None) is None
    assert P.build_entity_id("sensor", "RUTX11", "data_usage", "SIM 1", "3-1_sim1", "usage_rx_week") == "sensor.rutx11_sim_1_rx_week"


if __name__ == "__main__":
    n = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn(); n += 1; print("ok", name)
    print(f"{n} pruebas OK")
