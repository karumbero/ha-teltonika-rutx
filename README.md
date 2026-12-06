# Teltonika RUTX (unofficial) — Home Assistant

Read-only integration that exposes as much as the RutOS web API offers
(roughly what Modbus/SNMP/MQTT give, without configuring any of them).

**Status: 0.3.0, early.** Only verified on a RUTX11 with `RUTX_R_00.07.26.4`.
Other models/firmwares are expected to work (every data group is optional) but are untested.
Not affiliated with Teltonika. Provided "as is", without warranty; use at your own risk.

## Compatibility
| Router | Firmware | Status |
|---|---|---|
| RUTX11 | RUTX_R_00.07.26.4 | Tested on real hardware |
| Other RUTX / RUT models | any | Untested: may work, may miss or misread entities |

Tested with Home Assistant 2026.12.0.

## Entities (created only if your router reports the data)
- **Mobile modem**: signal quality, RSSI, RSRP, RSRQ, SINR, temperature, operator, connection type, band,
  network state, carrier aggregation, SIM state, data received/sent, connected, cell diagnostics.
- **System**: CPU load, RAM/flash usage, uptime, firmware.
- **Interfaces** (WAN, LAN, mobile, WireGuard…): up/down, bytes and packets in/out, IP.
- **Wi-Fi**: clients, channel, airtime utilisation, running.
- **GPS**: location (device tracker), satellites, speed, altitude, accuracy.
- **I/O**: digital input/output state. **Tailscale**: running, peers. **DHCP**: client count.
- **WireGuard**: whether each instance is enabled (switches planned for a later version).
- **Mobile data usage per SIM**: received/sent today, this week and this month (as the router's *Mobile Usage* page shows).
- **Identity**: hostname, device name, serial, MAC, CPU, build date. **Radios**: band, channel, frequency, TX power. **GPS**: latitude, longitude, UTC time. **Router time**, memory totals, hotspot and data-limit flags.

Entity ids follow one scheme: `<domain>.<device>_<item>_<what>` (e.g. `sensor.rutx11_mull_bcn_rx_bytes`). Entities that are noisy or personal are disabled by default; enable them from the entity page.

## Security: use a read-only user
**We strongly recommend connecting with a dedicated read-only user, never with `admin`/`root`.**
This integration only reads data (it logs in and sends `GET` requests), so it needs no write
permissions. A read-only user means that a bug, a misconfiguration or a leaked Home Assistant
backup cannot change or break your router. The credentials are stored in Home Assistant's
configuration, so give them as little power as possible.
In RutOS: *System > Administration > Users*, create a user in a read-only group.

## Setup
1. In RutOS create a dedicated **read-only** user (see above).
2. Install it (then restart Home Assistant):
   - **Marketplace** (Home Assistant 2026.11 or newer): *Settings > Marketplace > Add from link*,
     enter `karumbero/ha-teltonika-rutx` and select *Add*. (On older versions with HACS: add it as a
     custom repository of type *Integration*.)
   - **Manual**: copy `custom_components/teltonika_rutx` to `/config/custom_components/`.
3. *Settings > Devices & services > Add integration > Teltonika RUTX*.

The router uses a self-signed certificate by default: leave "Verify the TLS certificate" off, or install a valid one.

## Help us support more models
*Settings > Devices & services > Teltonika RUTX > ⋮ > Download diagnostics* produces a file with
personal data (serials, MACs, IMEI, IPs, coordinates, SSIDs) already stripped. Attach it to an issue.

## Development
`python3 tests/test_parsers.py` runs the parser tests against saved responses (no Home Assistant needed).
`python3 tools/gen_translations.py` regenerates the translations (`translations/en.json`, `es.json`).

## Disclaimer
This is an independent community project, **not affiliated with or endorsed by Teltonika**.
"Teltonika" and "RutOS" are trademarks of their respective owners. The software is provided
"as is", without warranty of any kind (see [LICENSE](LICENSE)). The integration is read-only
(it logs in and sends `GET` requests only), but you use it at your own risk and you are
responsible for your router and its configuration.
