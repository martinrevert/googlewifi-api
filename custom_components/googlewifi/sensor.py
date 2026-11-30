"""Sensors for Google WiFi."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfDataRate
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import GoogleWifiConfigEntry
from .coordinator import GoogleWifiDataUpdateCoordinator
from .entity import (
    GoogleWifiAccessPointEntity,
    GoogleWifiSystemEntity,
    get_device_name,
)


def _bps_to_mbps(value: Any) -> float | None:
    """Convert bits/bytes per second numeric string to Mbps."""
    if value is None:
        return None
    try:
        return round(float(value) / 1_000_000, 2)
    except (TypeError, ValueError):
        return None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoogleWifiConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Google WiFi sensors from a config entry."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = []

    for system_id, system in (coordinator.data or {}).items():
        entities.extend(
            [
                GoogleWifiPrioritizedDeviceSensor(coordinator, system_id),
                GoogleWifiConnectedDevicesSensor(coordinator, system_id),
                GoogleWifiTrafficSensor(
                    coordinator, system_id, "receiveSpeedBps", "download_speed"
                ),
                GoogleWifiTrafficSensor(
                    coordinator, system_id, "transmitSpeedBps", "upload_speed"
                ),
            ]
        )
        for ap_id in system.get("access_points") or {}:
            entities.append(
                GoogleWifiApFirmwareSensor(coordinator, system_id, ap_id)
            )

    async_add_entities(entities)


class GoogleWifiPrioritizedDeviceSensor(GoogleWifiSystemEntity, SensorEntity):
    """Sensor reporting the currently prioritized device on the network."""

    _attr_translation_key = "prioritized_device"
    _attr_icon = "mdi:star-circle"

    def __init__(
        self, coordinator: GoogleWifiDataUpdateCoordinator, system_id: str
    ) -> None:
        super().__init__(coordinator, system_id)
        self._attr_unique_id = f"{system_id}_prioritized_device"

    @property
    def native_value(self) -> str | None:
        """Return the name of the prioritized device, or None."""
        station_id = self.system_data.get("prioritized_station_id")
        if not station_id:
            return None
        devices = self.system_data.get("devices") or {}
        if station_id in devices:
            return get_device_name(station_id, devices[station_id])
        return str(station_id)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return station ID and expiration timestamp."""
        return {
            "system_id": self._system_id,
            "station_id": self.system_data.get("prioritized_station_id"),
            "prioritization_end_time": self.system_data.get(
                "prioritization_end_time"
            ),
        }


class GoogleWifiConnectedDevicesSensor(GoogleWifiSystemEntity, SensorEntity):
    """Sensor reporting the number of connected devices."""

    _attr_translation_key = "connected_devices"
    _attr_icon = "mdi:devices"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self, coordinator: GoogleWifiDataUpdateCoordinator, system_id: str
    ) -> None:
        super().__init__(coordinator, system_id)
        self._attr_unique_id = f"{system_id}_connected_devices"

    @property
    def native_value(self) -> int:
        """Return count of currently connected stations."""
        devices = self.system_data.get("devices") or {}
        return sum(1 for dev in devices.values() if dev.get("connected"))


class GoogleWifiTrafficSensor(GoogleWifiSystemEntity, SensorEntity):
    """Sensor reporting realtime WAN upload or download traffic."""

    _attr_device_class = SensorDeviceClass.DATA_RATE
    _attr_native_unit_of_measurement = UnitOfDataRate.MEGABITS_PER_SECOND
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        coordinator: GoogleWifiDataUpdateCoordinator,
        system_id: str,
        traffic_key: str,
        translation_key: str,
    ) -> None:
        super().__init__(coordinator, system_id)
        self._traffic_key = traffic_key
        self._attr_translation_key = translation_key
        self._attr_unique_id = f"{system_id}_{translation_key}"

    @property
    def native_value(self) -> float | None:
        """Return current traffic rate in Mbps."""
        traffic = self.system_data.get("groupTraffic") or {}
        return _bps_to_mbps(traffic.get(self._traffic_key))


class GoogleWifiApFirmwareSensor(GoogleWifiAccessPointEntity, SensorEntity):
    """Diagnostic sensor reporting access point firmware version."""

    _attr_translation_key = "firmware_version"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:chip"

    def __init__(
        self,
        coordinator: GoogleWifiDataUpdateCoordinator,
        system_id: str,
        ap_id: str,
    ) -> None:
        super().__init__(coordinator, system_id, ap_id)
        self._attr_unique_id = f"{ap_id}_firmware_version"

    @property
    def native_value(self) -> str | None:
        """Return firmware version string."""
        props = self.ap_data.get("accessPointProperties") or {}
        version = props.get("firmwareVersion")
        return str(version) if version else None
