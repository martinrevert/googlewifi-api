"""Base entities and device helpers for Google WiFi."""

from __future__ import annotations

import inspect
from typing import Any

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import GoogleWifiDataUpdateCoordinator

_SUPPORTS_VIA_DEVICE_ID = (
    "via_device_id" in inspect.signature(dr.DeviceRegistry.async_get_or_create).parameters
)


def _get_via_device_kwargs(
    coordinator: GoogleWifiDataUpdateCoordinator, system_id: str
) -> dict[str, Any]:
    """Return via_device_id (HA 2026.8+) or legacy via_device kwargs."""
    if not _SUPPORTS_VIA_DEVICE_ID:
        return {"via_device": (DOMAIN, system_id)}

    via_device_id = coordinator.system_device_ids.get(system_id)
    if via_device_id is None and coordinator.hass is not None:
        if hasattr(dr, "async_get_device_id_by_identifier"):
            via_device_id = dr.async_get_device_id_by_identifier(
                coordinator.hass,
                (DOMAIN, system_id),
                config_entry_id=coordinator.config_entry.entry_id,
            )
        else:
            dev_reg = dr.async_get(coordinator.hass)
            device = dev_reg.async_get_device(identifiers={(DOMAIN, system_id)})
            if device is not None:
                via_device_id = device.id
        if via_device_id is not None:
            coordinator.system_device_ids[system_id] = via_device_id

    if via_device_id is not None:
        return {"via_device_id": via_device_id}
    return {}


def get_system_name(system_id: str, system: dict[str, Any]) -> str:
    """Return a human-readable name for a Google WiFi system."""
    settings = system.get("groupSettings") or {}
    wlan = settings.get("wlanSettings") or {}
    ssid = wlan.get("privateSsid")
    if ssid:
        return f"Google WiFi ({ssid})"
    return f"Google WiFi {system_id[:8]}"


def get_ap_name(ap_id: str, ap: dict[str, Any]) -> str:
    """Return a human-readable name for an access point."""
    settings = ap.get("accessPointSettings") or {}
    other = settings.get("accessPointOtherSettings") or {}
    name = other.get("apName") or other.get("roomData", {}).get("name")
    if name:
        return str(name)
    return f"Access Point {ap_id[:8]}"


def get_device_name(device_id: str, device: dict[str, Any]) -> str:
    """Return a human-readable name for a connected station."""
    name = (
        device.get("friendlyName")
        or device.get("unfilteredFriendlyName")
        or device.get("friendlyType")
    )
    if name:
        return str(name)
    return f"Device {device_id[:8]}"


class GoogleWifiSystemEntity(CoordinatorEntity[GoogleWifiDataUpdateCoordinator]):
    """Base entity representing a Google WiFi system (network)."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: GoogleWifiDataUpdateCoordinator,
        system_id: str,
    ) -> None:
        """Initialize the system entity."""
        super().__init__(coordinator)
        self._system_id = system_id

    @property
    def system_data(self) -> dict[str, Any]:
        """Return current system payload from coordinator."""
        return (self.coordinator.data or {}).get(self._system_id, {})

    @property
    def available(self) -> bool:
        """Return True if coordinator has data for this system."""
        return super().available and self._system_id in (self.coordinator.data or {})

    @property
    def device_info(self) -> DeviceInfo:
        """Return device info for the Google WiFi system."""
        return DeviceInfo(
            identifiers={(DOMAIN, self._system_id)},
            manufacturer="Google",
            model="Google / Nest WiFi System",
            name=get_system_name(self._system_id, self.system_data),
        )


class GoogleWifiAccessPointEntity(CoordinatorEntity[GoogleWifiDataUpdateCoordinator]):
    """Base entity representing a Google WiFi access point (puck/router)."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: GoogleWifiDataUpdateCoordinator,
        system_id: str,
        ap_id: str,
    ) -> None:
        """Initialize the access point entity."""
        super().__init__(coordinator)
        self._system_id = system_id
        self._ap_id = ap_id

    @property
    def ap_data(self) -> dict[str, Any]:
        """Return current access point payload from coordinator."""
        system = (self.coordinator.data or {}).get(self._system_id, {})
        return (system.get("access_points") or {}).get(self._ap_id, {})

    @property
    def available(self) -> bool:
        """Return True if coordinator has data for this access point."""
        return super().available and bool(self.ap_data)

    @property
    def device_info(self) -> DeviceInfo:
        """Return device info for the access point."""
        props = self.ap_data.get("accessPointProperties") or {}
        return DeviceInfo(
            identifiers={(DOMAIN, f"ap_{self._ap_id}")},
            manufacturer="Google",
            model=props.get("hardwareType", "Google WiFi Access Point"),
            sw_version=props.get("firmwareVersion"),
            name=get_ap_name(self._ap_id, self.ap_data),
            **_get_via_device_kwargs(self.coordinator, self._system_id),
        )


class GoogleWifiDeviceEntity(CoordinatorEntity[GoogleWifiDataUpdateCoordinator]):
    """Base entity representing a client device on Google WiFi."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: GoogleWifiDataUpdateCoordinator,
        system_id: str,
        device_id: str,
    ) -> None:
        """Initialize the client device entity."""
        super().__init__(coordinator)
        self._system_id = system_id
        self._device_id = device_id

    @property
    def station_data(self) -> dict[str, Any]:
        """Return current station payload from coordinator."""
        system = (self.coordinator.data or {}).get(self._system_id, {})
        return (system.get("devices") or {}).get(self._device_id, {})

    @property
    def available(self) -> bool:
        """Return True if coordinator has data for this client device."""
        return super().available and bool(self.station_data)

    @property
    def device_info(self) -> DeviceInfo:
        """Return device info for the client device."""
        station = self.station_data
        mac = station.get("macAddress")
        connections = (
            {(CONNECTION_NETWORK_MAC, mac)}
            if isinstance(mac, str) and mac
            else set()
        )
        return DeviceInfo(
            identifiers={(DOMAIN, f"device_{self._device_id}")},
            connections=connections,
            model=station.get("friendlyType"),
            name=get_device_name(self._device_id, station),
            **_get_via_device_kwargs(self.coordinator, self._system_id),
        )
