"""Binary sensors for Google WiFi."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import GoogleWifiConfigEntry
from .coordinator import GoogleWifiDataUpdateCoordinator
from .entity import (
    GoogleWifiAccessPointEntity,
    GoogleWifiDeviceEntity,
    GoogleWifiSystemEntity,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoogleWifiConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Google WiFi binary sensors from a config entry."""
    coordinator = entry.runtime_data
    entities: list[BinarySensorEntity] = []

    for system_id, system in (coordinator.data or {}).items():
        entities.append(GoogleWifiSystemConnectivitySensor(coordinator, system_id))
        for ap_id in system.get("access_points") or {}:
            entities.append(
                GoogleWifiAccessPointConnectivitySensor(coordinator, system_id, ap_id)
            )
        for device_id in system.get("devices") or {}:
            entities.append(
                GoogleWifiDeviceConnectivitySensor(coordinator, system_id, device_id)
            )

    async_add_entities(entities)


class GoogleWifiSystemConnectivitySensor(GoogleWifiSystemEntity, BinarySensorEntity):
    """Connectivity sensor for the Google WiFi WAN link."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_translation_key = "wan_connectivity"

    def __init__(
        self, coordinator: GoogleWifiDataUpdateCoordinator, system_id: str
    ) -> None:
        super().__init__(coordinator, system_id)
        self._attr_unique_id = f"{system_id}_wan_connectivity"

    @property
    def is_on(self) -> bool:
        """Return True if WAN connection is online."""
        return str(self.system_data.get("status", "")).upper() == "ONLINE"


class GoogleWifiAccessPointConnectivitySensor(
    GoogleWifiAccessPointEntity, BinarySensorEntity
):
    """Connectivity sensor for a Google WiFi access point."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_translation_key = "ap_connectivity"

    def __init__(
        self,
        coordinator: GoogleWifiDataUpdateCoordinator,
        system_id: str,
        ap_id: str,
    ) -> None:
        super().__init__(coordinator, system_id, ap_id)
        self._attr_unique_id = f"{ap_id}_connectivity"

    @property
    def is_on(self) -> bool:
        """Return True if access point is online."""
        return str(self.ap_data.get("status", "")).upper() == "ONLINE"


class GoogleWifiDeviceConnectivitySensor(GoogleWifiDeviceEntity, BinarySensorEntity):
    """Connectivity sensor for a client device on Google WiFi."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_translation_key = "device_connectivity"

    def __init__(
        self,
        coordinator: GoogleWifiDataUpdateCoordinator,
        system_id: str,
        device_id: str,
    ) -> None:
        super().__init__(coordinator, system_id, device_id)
        self._attr_unique_id = f"{device_id}_connected"

    @property
    def is_on(self) -> bool:
        """Return True if client device is connected."""
        return bool(self.station_data.get("connected", False))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return extra details for the client device."""
        station = self.station_data
        return {
            "device_id": self._device_id,
            "system_id": self._system_id,
            "ip_addresses": station.get("ipAddresses"),
            "mac_address": station.get("macAddress"),
            "wireless_band": station.get("wirelessBand"),
            "connection_type": station.get("connectionType"),
        }
