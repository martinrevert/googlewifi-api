"""Buttons for Google WiFi actions."""

from __future__ import annotations

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import GoogleWifiConfigEntry
from .coordinator import GoogleWifiDataUpdateCoordinator
from .entity import GoogleWifiAccessPointEntity, GoogleWifiSystemEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoogleWifiConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Google WiFi buttons from a config entry."""
    coordinator = entry.runtime_data
    entities: list[ButtonEntity] = []

    for system_id, system in (coordinator.data or {}).items():
        entities.extend(
            [
                GoogleWifiClearPrioritizationButton(coordinator, system_id),
                GoogleWifiRestartSystemButton(coordinator, system_id),
                GoogleWifiSpeedTestButton(coordinator, system_id),
            ]
        )
        for ap_id in system.get("access_points") or {}:
            entities.append(
                GoogleWifiRestartApButton(coordinator, system_id, ap_id)
            )

    async_add_entities(entities)


class GoogleWifiClearPrioritizationButton(GoogleWifiSystemEntity, ButtonEntity):
    """Button to clear active device prioritization on the system."""

    _attr_translation_key = "clear_prioritization"
    _attr_icon = "mdi:star-off"

    def __init__(
        self, coordinator: GoogleWifiDataUpdateCoordinator, system_id: str
    ) -> None:
        super().__init__(coordinator, system_id)
        self._attr_unique_id = f"{system_id}_clear_prioritization"

    async def async_press(self) -> None:
        """Clear any active prioritization."""
        await self.coordinator.api.clear_prioritization(self._system_id)
        await self.coordinator.async_request_refresh()


class GoogleWifiRestartSystemButton(GoogleWifiSystemEntity, ButtonEntity):
    """Button to restart the entire Google WiFi network."""

    _attr_translation_key = "restart_system"
    _attr_device_class = ButtonDeviceClass.RESTART
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self, coordinator: GoogleWifiDataUpdateCoordinator, system_id: str
    ) -> None:
        super().__init__(coordinator, system_id)
        self._attr_unique_id = f"{system_id}_restart_system"

    async def async_press(self) -> None:
        """Restart the whole system."""
        await self.coordinator.api.restart_system(self._system_id)


class GoogleWifiSpeedTestButton(GoogleWifiSystemEntity, ButtonEntity):
    """Button to run a WAN speed test."""

    _attr_translation_key = "run_speed_test"
    _attr_icon = "mdi:speedometer"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self, coordinator: GoogleWifiDataUpdateCoordinator, system_id: str
    ) -> None:
        super().__init__(coordinator, system_id)
        self._attr_unique_id = f"{system_id}_run_speed_test"

    async def async_press(self) -> None:
        """Trigger a WAN speed test."""
        await self.coordinator.api.run_speed_test(self._system_id)
        await self.coordinator.async_request_refresh()


class GoogleWifiRestartApButton(GoogleWifiAccessPointEntity, ButtonEntity):
    """Button to restart a specific access point."""

    _attr_translation_key = "restart_ap"
    _attr_device_class = ButtonDeviceClass.RESTART
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: GoogleWifiDataUpdateCoordinator,
        system_id: str,
        ap_id: str,
    ) -> None:
        super().__init__(coordinator, system_id, ap_id)
        self._attr_unique_id = f"{ap_id}_restart"

    async def async_press(self) -> None:
        """Restart this access point."""
        await self.coordinator.api.restart_ap(self._ap_id)
