"""Sensors for Teltonika RUTX routers."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfDataRate,
    UnitOfInformation,
    UnitOfLength,
    UnitOfSpeed,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import RutxConfigEntry
from .coordinator import RutxCoordinator
from .entity import RutxEntity, async_setup_dynamic, async_setup_per_item
from .parsers import MAIN, airtime, carrier_aggregation, cell, epoch, first_ipv4, first_of, num, txt

DIAG = EntityCategory.DIAGNOSTIC


@dataclass(frozen=True, kw_only=True)
class RutxSensorDescription(SensorEntityDescription):
    """Sensor bound to one item of a feed."""

    feed: str
    value_fn: Callable[[dict[str, Any]], Any]
    attrs_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    item_filter: Callable[[dict[str, Any]], bool] | None = None


def _n(field: str) -> Callable[[dict[str, Any]], Any]:
    return lambda item: num(item.get(field))


def _t(field: str) -> Callable[[dict[str, Any]], Any]:
    return lambda item: txt(item.get(field))


def _load(item: dict[str, Any], key: str) -> Any:
    load = item.get("load")
    return num(load.get(key)) if isinstance(load, dict) else None


def _mem(item: dict[str, Any], key: str) -> Any:
    mem = item.get("memory")
    return num(mem.get(key)) if isinstance(mem, dict) else None


def _bytes(feed: str, key: str, field: str, **kw: Any) -> RutxSensorDescription:
    return RutxSensorDescription(
        feed=feed,
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        suggested_unit_of_measurement=UnitOfInformation.GIGABYTES,
        suggested_display_precision=2,
        value_fn=_n(field),
        **{"state_class": SensorStateClass.TOTAL_INCREASING, **kw},
    )


M = SensorStateClass.MEASUREMENT

SENSORS: tuple[RutxSensorDescription, ...] = (
    # --- modem -------------------------------------------------------------
    RutxSensorDescription(feed="modems", key="modem_signal_quality", translation_key="modem_signal_quality",
        native_unit_of_measurement=PERCENTAGE, state_class=M, value_fn=_n("signal_quality")),
    RutxSensorDescription(feed="modems", key="modem_rssi", translation_key="modem_rssi",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH, native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=M, value_fn=_n("rssi")),
    RutxSensorDescription(feed="modems", key="modem_rsrp", translation_key="modem_rsrp",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH, native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=M, value_fn=_n("rsrp")),
    RutxSensorDescription(feed="modems", key="modem_rsrq", translation_key="modem_rsrq",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH, native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS,
        state_class=M, value_fn=_n("rsrq")),
    RutxSensorDescription(feed="modems", key="modem_sinr", translation_key="modem_sinr",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH, native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS,
        state_class=M, value_fn=_n("sinr")),
    RutxSensorDescription(feed="modems", key="modem_temperature", translation_key="modem_temperature",
        device_class=SensorDeviceClass.TEMPERATURE, native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=M, value_fn=_n("temperature")),
    RutxSensorDescription(feed="modems", key="modem_operator", translation_key="modem_operator",
        value_fn=lambda i: txt(i.get("operator")) or txt(i.get("oper"))),
    RutxSensorDescription(feed="modems", key="modem_connection_type", translation_key="modem_connection_type",
        value_fn=lambda i: txt(i.get("conntype")) or txt(i.get("ntype"))),
    RutxSensorDescription(feed="modems", key="modem_band", translation_key="modem_band", value_fn=_t("band")),
    RutxSensorDescription(feed="modems", key="modem_network_state", translation_key="modem_network_state",
        value_fn=lambda i: txt(i.get("netstate")) or txt(i.get("operator_state"))),
    RutxSensorDescription(feed="modems", key="modem_state", translation_key="modem_state",
        entity_category=DIAG, value_fn=_t("state")),
    RutxSensorDescription(feed="modems", key="modem_active_sim", translation_key="modem_active_sim",
        entity_category=DIAG, value_fn=_n("active_sim")),
    RutxSensorDescription(feed="modems", key="modem_sim_state", translation_key="modem_sim_state",
        entity_category=DIAG, value_fn=_t("simstate")),
    RutxSensorDescription(feed="modems", key="modem_carrier_aggregation", translation_key="modem_carrier_aggregation",
        entity_category=DIAG, value_fn=lambda i: len(carrier_aggregation(i)) if i.get("ca_signal") is not None else None,
        attrs_fn=lambda i: {"bands": carrier_aggregation(i)}),
    RutxSensorDescription(feed="modems", key="modem_cell_id", translation_key="modem_cell_id",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_t("cellid")),
    RutxSensorDescription(feed="modems", key="modem_pcid", translation_key="modem_pcid",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=lambda i: num(cell(i, "pcid"))),
    RutxSensorDescription(feed="modems", key="modem_earfcn", translation_key="modem_earfcn",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=lambda i: num(cell(i, "earfcn"))),
    RutxSensorDescription(feed="modems", key="modem_tac", translation_key="modem_tac",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_t("tac")),
    RutxSensorDescription(feed="modems", key="modem_pin_left", translation_key="modem_pin_left",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_n("pinleft")),
    RutxSensorDescription(feed="modems", key="modem_puk_left", translation_key="modem_puk_left",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_n("pukleft")),
    RutxSensorDescription(feed="modems", key="modem_firmware", translation_key="modem_firmware",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_t("version")),
    _bytes("modems", "modem_rx_bytes", "rxbytes"),
    _bytes("modems", "modem_tx_bytes", "txbytes"),
    # --- system ------------------------------------------------------------
    RutxSensorDescription(feed="usage", key="cpu_load_1m", translation_key="cpu_load_1m",
        state_class=M, suggested_display_precision=2, value_fn=lambda i: _load(i, "min1")),
    RutxSensorDescription(feed="usage", key="cpu_load_5m", translation_key="cpu_load_5m",
        state_class=M, suggested_display_precision=2, entity_registry_enabled_default=False,
        value_fn=lambda i: _load(i, "min5")),
    RutxSensorDescription(feed="usage", key="cpu_load_15m", translation_key="cpu_load_15m",
        state_class=M, suggested_display_precision=2, entity_registry_enabled_default=False,
        value_fn=lambda i: _load(i, "min15")),
    RutxSensorDescription(feed="usage", key="ram_used_percent", translation_key="ram_used_percent",
        native_unit_of_measurement=PERCENTAGE, state_class=M, suggested_display_precision=0,
        value_fn=lambda i: _mem(i, "ram_percentage")),
    RutxSensorDescription(feed="usage", key="ram_free", translation_key="ram_free",
        device_class=SensorDeviceClass.DATA_SIZE, native_unit_of_measurement=UnitOfInformation.MEGABYTES,
        state_class=M, suggested_display_precision=0, entity_registry_enabled_default=False,
        value_fn=lambda i: _mem(i, "ram_free")),
    RutxSensorDescription(feed="usage", key="flash_used_percent", translation_key="flash_used_percent",
        native_unit_of_measurement=PERCENTAGE, state_class=M, suggested_display_precision=0,
        value_fn=lambda i: _mem(i, "flash_percentage")),
    RutxSensorDescription(feed="usage", key="flash_free", translation_key="flash_free",
        device_class=SensorDeviceClass.DATA_SIZE, native_unit_of_measurement=UnitOfInformation.MEGABYTES,
        state_class=M, suggested_display_precision=0, entity_registry_enabled_default=False,
        value_fn=lambda i: _mem(i, "flash_free")),
    RutxSensorDescription(feed="usage", key="uptime", translation_key="uptime",
        device_class=SensorDeviceClass.DURATION, native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.HOURS, suggested_display_precision=1,
        entity_category=DIAG, value_fn=_n("uptime_seconds")),
    RutxSensorDescription(feed="device", key="firmware_version", translation_key="firmware_version",
        entity_category=DIAG, value_fn=_t("fw_version")),
    RutxSensorDescription(feed="device", key="kernel_version", translation_key="kernel_version",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_t("kernel")),
    RutxSensorDescription(feed="device", key="hardware_revision", translation_key="hardware_revision",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_t("hwver")),
    RutxSensorDescription(feed="device", key="bootloader_version", translation_key="bootloader_version",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_t("blver")),
    # --- interfaces (WAN, LAN, mobile, WireGuard...) -------------------------
    _bytes("interfaces", "iface_rx_bytes", "rx_bytes"),
    _bytes("interfaces", "iface_tx_bytes", "tx_bytes"),
    RutxSensorDescription(feed="interfaces", key="iface_rx_packets", translation_key="iface_rx_packets",
        state_class=SensorStateClass.TOTAL_INCREASING, entity_registry_enabled_default=False,
        entity_category=DIAG, value_fn=_n("rx_packets")),
    RutxSensorDescription(feed="interfaces", key="iface_tx_packets", translation_key="iface_tx_packets",
        state_class=SensorStateClass.TOTAL_INCREASING, entity_registry_enabled_default=False,
        entity_category=DIAG, value_fn=_n("tx_packets")),
    RutxSensorDescription(feed="interfaces", key="iface_uptime", translation_key="iface_uptime",
        device_class=SensorDeviceClass.DURATION, native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.HOURS, suggested_display_precision=1,
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_n("uptime")),
    RutxSensorDescription(feed="interfaces", key="iface_ip_address", translation_key="iface_ip_address",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=first_ipv4),
    # --- Wi-Fi -------------------------------------------------------------
    RutxSensorDescription(feed="wireless", key="wifi_clients", translation_key="wifi_clients",
        state_class=M, value_fn=_n("num_assoc")),
    RutxSensorDescription(feed="wireless", key="wifi_channel", translation_key="wifi_channel",
        entity_category=DIAG, value_fn=_n("channel")),
    RutxSensorDescription(feed="wireless", key="wifi_noise", translation_key="wifi_noise",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH, native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=M, entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_n("noise")),
    RutxSensorDescription(feed="wireless", key="wifi_utilization", translation_key="wifi_utilization",
        native_unit_of_measurement=PERCENTAGE, state_class=M, entity_category=DIAG,
        value_fn=lambda i: num(airtime(i, "utilization"))),
    RutxSensorDescription(feed="wireless", key="wifi_bitrate", translation_key="wifi_bitrate",
        device_class=SensorDeviceClass.DATA_RATE, native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        state_class=M, suggested_display_precision=1, entity_category=DIAG, entity_registry_enabled_default=False,
        value_fn=lambda i: (num(i.get("bitrate")) or 0) / 1_000_000 if num(i.get("bitrate")) is not None else None),
    # --- failover ----------------------------------------------------------
    RutxSensorDescription(feed="failover", key="failover_status", translation_key="failover_status",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_t("status")),
    # --- GPS ---------------------------------------------------------------
    RutxSensorDescription(feed="gps", key="gps_satellites", translation_key="gps_satellites",
        state_class=M, value_fn=_n("satellites")),
    RutxSensorDescription(feed="gps", key="gps_speed", translation_key="gps_speed",
        device_class=SensorDeviceClass.SPEED, native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        state_class=M, value_fn=_n("speed")),
    RutxSensorDescription(feed="gps", key="gps_altitude", translation_key="gps_altitude",
        device_class=SensorDeviceClass.DISTANCE, native_unit_of_measurement=UnitOfLength.METERS,
        state_class=M, value_fn=_n("altitude")),
    RutxSensorDescription(feed="gps", key="gps_accuracy", translation_key="gps_accuracy",
        state_class=M, entity_category=DIAG, value_fn=_n("accuracy")),
    RutxSensorDescription(feed="gps", key="gps_heading", translation_key="gps_heading",
        native_unit_of_measurement="°", state_class=M, entity_category=DIAG, value_fn=_n("angle")),
    RutxSensorDescription(feed="gps", key="gps_fix", translation_key="gps_fix",
        entity_category=DIAG, value_fn=_n("fix_status")),
    # --- Tailscale ---------------------------------------------------------
    RutxSensorDescription(feed="tailscale", key="tailscale_peers_online", translation_key="tailscale_peers_online",
        state_class=M, value_fn=lambda i: num((i.get("peers") or {}).get("online")) if isinstance(i.get("peers"), dict) else None),
    RutxSensorDescription(feed="tailscale", key="tailscale_peers_total", translation_key="tailscale_peers_total",
        state_class=M, entity_category=DIAG, entity_registry_enabled_default=False,
        value_fn=lambda i: num((i.get("peers") or {}).get("total")) if isinstance(i.get("peers"), dict) else None),
    RutxSensorDescription(feed="tailscale", key="tailscale_version", translation_key="tailscale_version",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_t("version")),
    # --- DHCP --------------------------------------------------------------
    RutxSensorDescription(feed="dhcp", key="dhcp_clients", translation_key="dhcp_clients",
        state_class=M, value_fn=_n("count"),
        attrs_fn=lambda i: {"leases": [
            {"hostname": txt(x.get("hostname")), "ip": txt(x.get("ipaddr")), "interface": txt(x.get("interface"))}
            for x in i.get("leases", []) if isinstance(x, dict)]}),
)


def _mb(feed: str, key: str, getter: Callable[[dict[str, Any]], Any], **kw: Any) -> RutxSensorDescription:
    return RutxSensorDescription(
        feed=feed, key=key, translation_key=key,
        device_class=SensorDeviceClass.DATA_SIZE, native_unit_of_measurement=UnitOfInformation.MEGABYTES,
        suggested_display_precision=0, state_class=M, value_fn=getter, **kw)


def _tailscale_ram(item: dict[str, Any]) -> Any:
    ram = item.get("ram_usage")
    used = num(ram.get("used")) if isinstance(ram, dict) else None
    return None if used is None else used / 1_048_576


EXTRA_SENSORS: tuple[RutxSensorDescription, ...] = (
    # --- identity (Modbus: hostname, serial, MAC, device name) ---------------
    RutxSensorDescription(feed="device", key="hostname", translation_key="hostname",
        entity_category=DIAG, value_fn=_t("hostname")),
    RutxSensorDescription(feed="device", key="device_name", translation_key="device_name",
        entity_category=DIAG, value_fn=_t("device_name")),
    RutxSensorDescription(feed="device", key="serial_number", translation_key="serial_number",
        entity_category=DIAG, value_fn=_t("serial")),
    RutxSensorDescription(feed="device", key="lan_mac", translation_key="lan_mac",
        entity_category=DIAG, value_fn=_t("mac")),
    RutxSensorDescription(feed="device", key="wan_mac", translation_key="wan_mac",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_t("mac_eth")),
    RutxSensorDescription(feed="device", key="cpu_cores", translation_key="cpu_cores",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_n("cpu_count")),
    RutxSensorDescription(feed="device", key="cpu_model", translation_key="cpu_model",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_t("cpu_model")),
    RutxSensorDescription(feed="device", key="firmware_build_date", translation_key="firmware_build_date",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_t("build_date")),
    RutxSensorDescription(feed="device", key="board_name", translation_key="board_name",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_t("board_name")),
    # --- time / memory -----------------------------------------------------
    RutxSensorDescription(feed="usage", key="router_time", translation_key="router_time",
        device_class=SensorDeviceClass.TIMESTAMP, entity_category=DIAG, entity_registry_enabled_default=False,
        value_fn=lambda i: epoch(i.get("localtime"))),
    _mb("usage", "ram_total", lambda i: _mem(i, "ram_total"), entity_category=DIAG, entity_registry_enabled_default=False),
    _mb("usage", "flash_total", lambda i: _mem(i, "flash_total"), entity_category=DIAG, entity_registry_enabled_default=False),
    _mb("usage", "flash_used", lambda i: _mem(i, "flash_used"), entity_registry_enabled_default=False),
    RutxSensorDescription(feed="usage", key="load_average", translation_key="load_average",
        state_class=M, suggested_display_precision=2, entity_registry_enabled_default=False, value_fn=_n("loadavg")),
    # --- modem -------------------------------------------------------------
    RutxSensorDescription(feed="modems", key="modem_mcc", translation_key="modem_mcc",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=lambda i: txt(cell(i, "mcc"))),
    RutxSensorDescription(feed="modems", key="modem_mnc", translation_key="modem_mnc",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=lambda i: txt(cell(i, "mnc"))),
    RutxSensorDescription(feed="modems", key="modem_bandwidth", translation_key="modem_bandwidth",
        native_unit_of_measurement="MHz", entity_category=DIAG, entity_registry_enabled_default=False,
        value_fn=lambda i: num(cell(i, "bandwidth"))),
    RutxSensorDescription(feed="modems", key="modem_sim_count", translation_key="modem_sim_count",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_n("sim_count")),
    RutxSensorDescription(feed="modems", key="modem_mobile_stage", translation_key="modem_mobile_stage",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_n("mobile_stage")),
    # --- interfaces --------------------------------------------------------
    RutxSensorDescription(feed="interfaces", key="iface_gateway", translation_key="iface_gateway",
        entity_category=DIAG, entity_registry_enabled_default=False,
        value_fn=lambda i: txt(i.get("gwaddr")) if txt(i.get("gwaddr")) not in (None, "0.0.0.0") else None),
    RutxSensorDescription(feed="interfaces", key="iface_dns", translation_key="iface_dns",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=lambda i: first_of(i, "dnsaddrs")),
    RutxSensorDescription(feed="interfaces", key="iface_protocol", translation_key="iface_protocol",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_t("proto")),
    # --- Wi-Fi -------------------------------------------------------------
    RutxSensorDescription(feed="wireless", key="wifi_signal", translation_key="wifi_signal",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH, native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=M, entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_n("signal")),
    RutxSensorDescription(feed="wireless", key="wifi_quality", translation_key="wifi_quality",
        native_unit_of_measurement=PERCENTAGE, state_class=M, entity_category=DIAG,
        entity_registry_enabled_default=False, value_fn=_n("quality")),
    RutxSensorDescription(feed="wireless", key="wifi_band", translation_key="wifi_band",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_t("band")),
    RutxSensorDescription(feed="wireless", key="wifi_ssid", translation_key="wifi_ssid",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_t("ssid")),
    RutxSensorDescription(feed="wireless_devices", key="radio_band", translation_key="radio_band",
        entity_category=DIAG, value_fn=_t("band")),
    RutxSensorDescription(feed="wireless_devices", key="radio_channel", translation_key="radio_channel",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=_n("channel")),
    RutxSensorDescription(feed="wireless_devices", key="radio_frequency", translation_key="radio_frequency",
        native_unit_of_measurement="MHz", entity_category=DIAG, entity_registry_enabled_default=False,
        value_fn=_n("frequency")),
    RutxSensorDescription(feed="wireless_devices", key="radio_txpower", translation_key="radio_txpower",
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT, entity_category=DIAG,
        entity_registry_enabled_default=False, value_fn=_n("txpower")),
    # --- GPS ---------------------------------------------------------------
    RutxSensorDescription(feed="gps", key="gps_latitude", translation_key="gps_latitude",
        native_unit_of_measurement="°", suggested_display_precision=6, entity_category=DIAG,
        value_fn=_n("latitude")),
    RutxSensorDescription(feed="gps", key="gps_longitude", translation_key="gps_longitude",
        native_unit_of_measurement="°", suggested_display_precision=6, entity_category=DIAG,
        value_fn=_n("longitude")),
    RutxSensorDescription(feed="gps", key="gps_time", translation_key="gps_time",
        device_class=SensorDeviceClass.TIMESTAMP, entity_category=DIAG,
        value_fn=lambda i: epoch(i.get("utc_timestamp"))),
    # --- Tailscale ---------------------------------------------------------
    RutxSensorDescription(feed="tailscale", key="tailscale_ip", translation_key="tailscale_ip",
        entity_category=DIAG, entity_registry_enabled_default=False, value_fn=lambda i: first_of(i, "ip")),
    _mb("tailscale", "tailscale_ram", _tailscale_ram, entity_category=DIAG, entity_registry_enabled_default=False),
)

SENSORS = SENSORS + EXTRA_SENSORS + (
    _bytes("data_usage", "usage_rx_day", "rx_day", state_class=SensorStateClass.MEASUREMENT),
    _bytes("data_usage", "usage_tx_day", "tx_day", state_class=SensorStateClass.MEASUREMENT),
    _bytes("data_usage", "usage_rx_week", "rx_week", state_class=SensorStateClass.MEASUREMENT),
    _bytes("data_usage", "usage_tx_week", "tx_week", state_class=SensorStateClass.MEASUREMENT),
    _bytes("data_usage", "usage_rx_month", "rx_month", state_class=SensorStateClass.MEASUREMENT),
    _bytes("data_usage", "usage_tx_month", "tx_month", state_class=SensorStateClass.MEASUREMENT),
)

SENSORS = SENSORS + (
    # Which connection carries the traffic (needs writing allowed: it reads the WAN config).
    RutxSensorDescription(
        feed="internet_exit", key="internet_exit", translation_key="internet_exit", icon="mdi:web",
        value_fn=_t("label"),
        attrs_fn=lambda i: {"wan": i.get("wan"), "prioridad": i.get("metric"), "ip": i.get("ip")},
    ),
)

EXT_WIFI = RutxSensorDescription(feed="wifi_external", key="ext_wifi", translation_key="ext_wifi",
    icon="mdi:wifi-arrow-left-right", value_fn=lambda i: None)
WIFI_STATUS = RutxSensorDescription(feed="device", key="wifi_status", translation_key="wifi_status",
    icon="mdi:wifi-sync", value_fn=lambda i: None)

_EXT_STATES = {
    "es": {"connected": "Conectado", "connecting": "Conectando", "disconnected": "Sin conexión"},
    "en": {"connected": "Connected", "connecting": "Connecting", "disconnected": "Not connected"},
}


async def async_setup_entry(
    hass: HomeAssistant, entry: RutxConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_setup_dynamic(
        coordinator,
        async_add_entities,
        SENSORS,
        lambda coord, desc, item_id: RutxSensor(coord, desc, item_id),
        entry.async_on_unload,
    )
    if coordinator.write_client and (coordinator.data or {}).get("wireless_devices"):
        async_add_entities([RutxWifiStatusSensor(coordinator, WIFI_STATUS, MAIN)])
        async_setup_per_item(
            coordinator, async_add_entities, "wifi_external",
            lambda coord, key: RutxExternalWifiSensor(coord, EXT_WIFI, key),
            entry.async_on_unload,
        )


class RutxSensor(RutxEntity, SensorEntity):
    """A sensor reading one field of one feed item."""

    entity_description: RutxSensorDescription
    _entity_domain = "sensor"

    def __init__(self, coordinator: RutxCoordinator, description: RutxSensorDescription, item_id: str) -> None:
        super().__init__(coordinator, description, description.feed, item_id)

    @property
    def native_value(self) -> Any:
        item = self._item
        return None if item is None else self.entity_description.value_fn(item)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        item = self._item
        fn = self.entity_description.attrs_fn
        return fn(item) if (fn and item is not None) else None


class RutxExternalWifiSensor(RutxSensor):
    """One external Wi-Fi the router is a client of: state and details."""

    @property
    def name(self) -> str:
        item = self._item or {}
        base = "Wi-Fi externo" if self.hass.config.language == "es" else "External Wi-Fi"
        return f"{base} {item.get('ssid', '')} ({item.get('band', '')})"

    @property
    def native_value(self) -> str | None:
        item = self._item
        if item is None:
            return None
        states = _EXT_STATES.get(self.hass.config.language, _EXT_STATES["en"])
        return states.get(item["state"], item["state"])

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        item = self._item
        if item is None:
            return None
        exit_wan = (self.coordinator.data or {}).get("internet_exit", {}).get(MAIN, {}).get("wan")
        return {
            "ssid": item["ssid"],
            "banda": item["band"],
            "senal_dbm": item["signal"],
            "ip": item["ip"],
            "wan": item["wan"],
            "prioridad": item["metric"],
            "salida_a_internet": bool(item["wan"]) and item["wan"] == exit_wan,
            "estado_radio": item["wpa_state"],
        }


class RutxWifiStatusSensor(RutxSensor):
    """What the last connect/disconnect did (connecting takes 1-3 minutes)."""

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success

    @property
    def native_value(self) -> str:
        status = self.coordinator.wifi_status
        if self.coordinator.wifi_busy or status.get("state") == "error":
            return str(status.get("message") or "")[:255]
        # Otherwise, what the router says now (also right after a restart).
        es = self.hass.config.language == "es"
        external = (self.coordinator.data or {}).get("wifi_external", {}).values()
        up = [v for v in external if v["state"] == "connected"]
        if up:
            v = up[0]
            text = f"Conectado a {v['ssid']} ({v['band']})" if es else f"Connected to {v['ssid']} ({v['band']})"
            return f"{text} · IP {v['ip']} · {v['signal']} dBm"
        if any(v["state"] == "connecting" for v in external):
            return "Conectando…" if es else "Connecting…"
        return "Desconectado" if es else "Disconnected"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        status = self.coordinator.wifi_status
        return {"estado": status.get("state"), "ssid": status.get("ssid"),
                "ocupado": self.coordinator.wifi_busy}
