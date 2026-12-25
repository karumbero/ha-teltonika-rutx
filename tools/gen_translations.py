#!/usr/bin/env python3
"""Genera translations/{en,es}.json desde una única tabla."""
import json
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent / "custom_components" / "teltonika_rutx"

# clave: (en, es)
SENSORS = {
    "modem_signal_quality": ("{item} signal quality", "{item} calidad de señal"),
    "modem_rssi": ("{item} RSSI", "{item} RSSI"),
    "modem_rsrp": ("{item} RSRP", "{item} RSRP"),
    "modem_rsrq": ("{item} RSRQ", "{item} RSRQ"),
    "modem_sinr": ("{item} SINR", "{item} SINR"),
    "modem_temperature": ("{item} temperature", "{item} temperatura"),
    "modem_operator": ("{item} operator", "{item} operador"),
    "modem_connection_type": ("{item} connection type", "{item} tipo de conexión"),
    "modem_band": ("{item} band", "{item} banda"),
    "modem_network_state": ("{item} network state", "{item} estado de red"),
    "modem_state": ("{item} state", "{item} estado"),
    "modem_active_sim": ("{item} active SIM", "{item} SIM activa"),
    "modem_sim_state": ("{item} SIM state", "{item} estado de la SIM"),
    "modem_carrier_aggregation": ("{item} carrier aggregation bands", "{item} bandas en agregación"),
    "modem_cell_id": ("{item} cell ID", "{item} ID de celda"),
    "modem_pcid": ("{item} physical cell ID", "{item} ID físico de celda"),
    "modem_earfcn": ("{item} EARFCN", "{item} EARFCN"),
    "modem_tac": ("{item} TAC", "{item} TAC"),
    "modem_pin_left": ("{item} PIN attempts left", "{item} intentos de PIN restantes"),
    "modem_puk_left": ("{item} PUK attempts left", "{item} intentos de PUK restantes"),
    "modem_firmware": ("{item} firmware", "{item} firmware"),
    "modem_rx_bytes": ("{item} data received", "{item} datos recibidos"),
    "modem_tx_bytes": ("{item} data sent", "{item} datos enviados"),
    "cpu_load_1m": ("CPU load (1 min)", "Carga de CPU (1 min)"),
    "cpu_load_5m": ("CPU load (5 min)", "Carga de CPU (5 min)"),
    "cpu_load_15m": ("CPU load (15 min)", "Carga de CPU (15 min)"),
    "ram_used_percent": ("RAM used", "RAM usada"),
    "ram_free": ("RAM free", "RAM libre"),
    "flash_used_percent": ("Flash used", "Flash usada"),
    "flash_free": ("Flash free", "Flash libre"),
    "uptime": ("Uptime", "Tiempo en marcha"),
    "firmware_version": ("Firmware version", "Versión de firmware"),
    "kernel_version": ("Kernel version", "Versión del kernel"),
    "hardware_revision": ("Hardware revision", "Revisión de hardware"),
    "bootloader_version": ("Bootloader version", "Versión del bootloader"),
    "iface_rx_bytes": ("{item} received", "{item} recibido"),
    "iface_tx_bytes": ("{item} sent", "{item} enviado"),
    "iface_rx_packets": ("{item} packets received", "{item} paquetes recibidos"),
    "iface_tx_packets": ("{item} packets sent", "{item} paquetes enviados"),
    "iface_uptime": ("{item} uptime", "{item} tiempo activa"),
    "iface_ip_address": ("{item} IP address", "{item} dirección IP"),
    "wifi_clients": ("{item} connected clients", "{item} clientes conectados"),
    "wifi_channel": ("{item} channel", "{item} canal"),
    "wifi_noise": ("{item} noise", "{item} ruido"),
    "wifi_utilization": ("{item} airtime utilization", "{item} uso del aire"),
    "wifi_bitrate": ("{item} bitrate", "{item} velocidad de enlace"),
    "failover_status": ("{item} failover status", "{item} estado de failover"),
    "gps_satellites": ("GPS satellites", "Satélites GPS"),
    "gps_speed": ("GPS speed", "Velocidad GPS"),
    "gps_altitude": ("GPS altitude", "Altitud GPS"),
    "gps_accuracy": ("GPS accuracy", "Precisión GPS"),
    "gps_heading": ("GPS heading", "Rumbo GPS"),
    "gps_fix": ("GPS fix status", "Estado del fix GPS"),
    "tailscale_peers_online": ("Tailscale peers online", "Tailscale pares en línea"),
    "tailscale_peers_total": ("Tailscale peers total", "Tailscale pares totales"),
    "tailscale_version": ("Tailscale version", "Versión de Tailscale"),
    "dhcp_clients": ("DHCP clients", "Clientes DHCP"),
    "hostname": ("Hostname", "Nombre de host"),
    "device_name": ("Device name", "Nombre del dispositivo"),
    "serial_number": ("Serial number", "Número de serie"),
    "lan_mac": ("LAN MAC address", "MAC de la LAN"),
    "wan_mac": ("WAN MAC address", "MAC de la WAN"),
    "cpu_cores": ("CPU cores", "Núcleos de CPU"),
    "cpu_model": ("CPU model", "Modelo de CPU"),
    "firmware_build_date": ("Firmware build date", "Fecha de compilación del firmware"),
    "board_name": ("Board name", "Nombre de la placa"),
    "router_time": ("Router time", "Hora del router"),
    "ram_total": ("RAM total", "RAM total"),
    "flash_total": ("Flash total", "Flash total"),
    "flash_used": ("Flash used (size)", "Flash usada (tamaño)"),
    "load_average": ("Load average", "Carga media"),
    "modem_mcc": ("{item} MCC", "{item} MCC"),
    "modem_mnc": ("{item} MNC", "{item} MNC"),
    "modem_bandwidth": ("{item} bandwidth", "{item} ancho de banda"),
    "modem_sim_count": ("{item} SIM slots", "{item} ranuras SIM"),
    "modem_mobile_stage": ("{item} mobile stage", "{item} fase móvil"),
    "iface_gateway": ("{item} gateway", "{item} puerta de enlace"),
    "iface_dns": ("{item} DNS server", "{item} servidor DNS"),
    "iface_protocol": ("{item} protocol", "{item} protocolo"),
    "wifi_signal": ("{item} signal", "{item} señal"),
    "wifi_quality": ("{item} quality", "{item} calidad"),
    "wifi_band": ("{item} band", "{item} banda"),
    "wifi_ssid": ("{item} SSID", "{item} SSID"),
    "radio_band": ("Radio {item} band", "Radio {item} banda"),
    "radio_channel": ("Radio {item} channel", "Radio {item} canal"),
    "radio_frequency": ("Radio {item} frequency", "Radio {item} frecuencia"),
    "radio_txpower": ("Radio {item} transmit power", "Radio {item} potencia de transmisión"),
    "gps_latitude": ("GPS latitude", "Latitud GPS"),
    "gps_longitude": ("GPS longitude", "Longitud GPS"),
    "gps_time": ("GPS time", "Hora GPS"),
    "tailscale_ip": ("Tailscale IP", "IP de Tailscale"),
    "usage_rx_day": ("{item} data received today", "{item} datos recibidos hoy"),
    "usage_tx_day": ("{item} data sent today", "{item} datos enviados hoy"),
    "usage_rx_week": ("{item} data received this week", "{item} datos recibidos esta semana"),
    "usage_tx_week": ("{item} data sent this week", "{item} datos enviados esta semana"),
    "usage_rx_month": ("{item} data received this month", "{item} datos recibidos este mes"),
    "usage_tx_month": ("{item} data sent this month", "{item} datos enviados este mes"),
    "tailscale_ram": ("Tailscale memory", "Memoria de Tailscale"),
    "internet_exit": ("Internet exit", "Salida a internet"),
    "ext_wifi": ("External Wi-Fi {item}", "Wi-Fi externo {item}"),
    "wifi_status": ("External Wi-Fi: status", "Wi-Fi externo: estado"),
}
BINARY = {
    "modem_connected": ("{item} connected", "{item} conectado"),
    "modem_sim_inserted": ("{item} SIM inserted", "{item} SIM insertada"),
    "iface_up": ("{item} up", "{item} activa"),
    "wifi_up": ("{item} running", "{item} en marcha"),
    "io_state": ("I/O {item}", "E/S {item}"),
    "tailscale_running": ("Tailscale running", "Tailscale en marcha"),
    "wireguard_enabled": ("WireGuard {item} enabled", "WireGuard {item} habilitada"),
    "modem_volte": ("{item} VoLTE", "{item} VoLTE"),
    "radio_up": ("Radio {item} running", "Radio {item} en marcha"),
    "hotspot_enabled": ("Hotspot enabled", "Hotspot habilitado"),
    "data_limit_enabled": ("{item} data limit enabled", "{item} límite de datos habilitado"),
}
TRACKER = {"gps_location": ("Location", "Ubicación")}

# Only with writing allowed
SWITCH = {
    "wifi_enabled": ("Wi-Fi {item}", "Wi-Fi {item}"),
    "mobile_data": ("Mobile data", "Datos móviles"),
}
BUTTON = {
    "modem_switch_sim": ("Switch SIM", "Cambiar de SIM"),
    "wifi_scan": ("Scan Wi-Fi networks", "Buscar redes Wi-Fi"),
    "wifi_connect": ("Connect to external Wi-Fi", "Conectar al Wi-Fi externo"),
    "ext_wifi_disconnect": ("{item}", "{item}"),
}
SELECT = {
    "vpn": ("VPN", "VPN"),
    "wifi_networks": ("Networks found", "Redes encontradas"),
}
TEXT = {
    "wifi_password": ("External Wi-Fi password", "Contraseña del Wi-Fi externo"),
}

UI = {
    "en": {
        "config": {
            "step": {
                "user": {
                    "title": "Connect to the router",
                    "description": "Use a dedicated read-only user (RutOS: System > Administration > Users).",
                    "data": {"host": "Host (IP or name)", "username": "Username", "password": "Password",
                             "use_https": "Use HTTPS", "verify_ssl": "Verify the TLS certificate"},
                    "data_description": {"verify_ssl": "Leave off for the router's default self-signed certificate."},
                },
                "reauth_confirm": {"title": "Re-authenticate", "data": {"username": "Username", "password": "Password"}},
            },
            "error": {"cannot_connect": "Cannot connect to the router", "invalid_auth": "Invalid username or password",
                      "ssl_error": "TLS certificate error: turn off certificate verification or use a valid certificate",
                      "unknown": "Unexpected error"},
            "abort": {"already_configured": "This router is already configured",
                      "reauth_successful": "Re-authentication successful"},
        },
        "options": {"step": {"init": {"title": "Options", "data": {"scan_interval": "Update interval (seconds)", "allow_write": "Allow writing (controls)"}}, "write": {"title": "User with write permission", "data": {"write_username": "Username", "write_password": "Password (blank: keep the current one)"}}}, "error": {"cannot_connect": "Cannot connect to the router", "invalid_auth": "Invalid username or password"}},
    },
    "es": {
        "config": {
            "step": {
                "user": {
                    "title": "Conectar con el router",
                    "description": "Usa un usuario dedicado de solo lectura (RutOS: Sistema > Administración > Usuarios).",
                    "data": {"host": "Host (IP o nombre)", "username": "Usuario", "password": "Contraseña",
                             "use_https": "Usar HTTPS", "verify_ssl": "Verificar el certificado TLS"},
                    "data_description": {"verify_ssl": "Déjalo desactivado con el certificado autofirmado de fábrica."},
                },
                "reauth_confirm": {"title": "Volver a autenticar", "data": {"username": "Usuario", "password": "Contraseña"}},
            },
            "error": {"cannot_connect": "No se puede conectar con el router", "invalid_auth": "Usuario o contraseña no válidos",
                      "ssl_error": "Error de certificado TLS: desactiva la verificación o usa un certificado válido",
                      "unknown": "Error inesperado"},
            "abort": {"already_configured": "Este router ya está configurado",
                      "reauth_successful": "Reautenticación correcta"},
        },
        "options": {"step": {"init": {"title": "Opciones", "data": {"scan_interval": "Intervalo de actualización (segundos)", "allow_write": "Permitir escritura (controles)"}}, "write": {"title": "Usuario con permiso de escritura", "data": {"write_username": "Usuario", "write_password": "Contraseña (en blanco: conservar la actual)"}}}, "error": {"cannot_connect": "No se puede conectar con el router", "invalid_auth": "Usuario o contraseña no válidos"}},
    },
}

# Names of fixed options: (platform, key) -> {option: (en, es)}
STATES = {("select", "vpn"): {"off": ("Disconnected", "Desconectada")}}

def build(idx, lang):
    pick = lambda t: {k: {"name": v[idx]} for k, v in t.items()}
    entity = {"sensor": pick(SENSORS), "binary_sensor": pick(BINARY), "device_tracker": pick(TRACKER),
                                    "switch": pick(SWITCH), "button": pick(BUTTON), "select": pick(SELECT), "text": pick(TEXT)}
    for (platform, key), states in STATES.items():
        entity[platform][key]["state"] = {k: v[idx] for k, v in states.items()}
    return {**UI[lang], "entity": entity}

def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")

(DIR / "translations").mkdir(exist_ok=True)
write(DIR / "translations" / "en.json", build(0, "en"))
write(DIR / "translations" / "es.json", build(1, "es"))
print("ok")
