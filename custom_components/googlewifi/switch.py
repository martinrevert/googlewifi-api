"""Switches for Google WiFi device prioritization and pausing."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import GoogleWifiConfigEntry
from .coordinator import GoogleWifiDataUpdateCoordinator
from .entity import GoogleWifiDeviceEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoogleWifiConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Google WiFi switches from a config entry."""
    coordinator = entry.runtime_data
    entities: list[SwitchEntity] = []

    for system_id, system in (coordinator.data or {}).items():
        for device_id in system.get("devices") or {}:
            entities.append(
                GoogleWifiPrioritizeSwitch(coordinator, system_id, device_id)
            )
            entities.append(
                GoogleWifiPauseSwitch(coordinator, system_id, device_id)
            )

    async_add_entities(entities)


class GoogleWifiPrioritizeSwitch(GoogleWifiDeviceEntity, SwitchEntity):
    """Switch to prioritize a specific device on Google WiFi."""

    _attr_translation_key = "prioritize_device"
    _attr_icon = "mdi:star-circle-outline"

    def __init__(
        self,
        coordinator: GoogleWifiDataUpdateCoordinator,
        system_id: str,
        device_id: str,
    ) -> None:
        super().__init__(coordinator, system_id, device_id)
        self._attr_unique_id = f"{device_id}_prioritized"

    @property
    def is_on(self) -> bool:
        """Return True if this device is currently prioritized."""
        return bool(self.station_data.get("prioritized", False))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return identifiers useful for automations and n8n."""
        system = (self.coordinator.data or {}).get(self._system_id, {})
        return {
            "system_id": self._system_id,
            "device_id": self._device_id,
            "prioritization_end_time": (
                system.get("prioritization_end_time") if self.is_on else None
            ),
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Prioritize this device using the configured default duration."""
        await self.coordinator.api.prioritize_device(
            self._system_id,
            self._device_id,
            self.coordinator.default_prioritization_hours,
        )
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Clear prioritization on the system."""
        await self.coordinator.api.clear_prioritization(self._system_id)
        await self.coordinator.async_request_refresh()


class GoogleWifiPauseSwitch(GoogleWifiDeviceEntity, SwitchEntity):
    """Switch to pause or unpause internet access for a device."""

    _attr_translation_key = "pause_device"
    _attr_icon = "mdi:pause-circle-outline"

    def __init__(
        self,
        coordinator: GoogleWifiDataUpdateCoordinator,
        system_id: str,
        device_id: str,
    ) -> None:
        super().__init__(coordinator, system_id, device_id)
        self._attr_unique_id = f"{device_id}_paused"

    @property
    def is_on(self) -> bool:
        """Return True if internet access is paused for this device."""
        return bool(self.station_data.get("paused", False))

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Pause internet access for this device."""
        await self.coordinator.api.pause_device(
            self._system_id, self._device_id, True
        )
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Resume internet access for this device."""
        await self.coordinator.api.pause_device(
            self._system_id, self._device_id, False
        )
        await self.coordinator.async_request_refresh()
