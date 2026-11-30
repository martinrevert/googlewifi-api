"""Light entities for Google WiFi access point status LEDs."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import ATTR_BRIGHTNESS, ColorMode, LightEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import GoogleWifiConfigEntry
from .coordinator import GoogleWifiDataUpdateCoordinator
from .entity import GoogleWifiAccessPointEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoogleWifiConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Google WiFi access point status lights."""
    coordinator = entry.runtime_data
    entities: list[LightEntity] = []

    for system_id, system in (coordinator.data or {}).items():
        for ap_id in system.get("access_points") or {}:
            entities.append(
                GoogleWifiAccessPointLight(coordinator, system_id, ap_id)
            )

    async_add_entities(entities)


class GoogleWifiAccessPointLight(GoogleWifiAccessPointEntity, LightEntity):
    """Status light brightness control for a Google WiFi access point."""

    _attr_translation_key = "status_light"
    _attr_color_mode = ColorMode.BRIGHTNESS
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: GoogleWifiDataUpdateCoordinator,
        system_id: str,
        ap_id: str,
    ) -> None:
        super().__init__(coordinator, system_id, ap_id)
        self._attr_unique_id = f"{ap_id}_light"

    def _intensity(self) -> int:
        """Return 0-100 LED intensity from access point settings."""
        settings = self.ap_data.get("accessPointSettings") or {}
        lighting = settings.get("lightingSettings") or {}
        try:
            return max(0, min(100, int(lighting.get("intensity", 0))))
        except (TypeError, ValueError):
            return 0

    @property
    def is_on(self) -> bool:
        """Return True if LED intensity is greater than 0."""
        return self._intensity() > 0

    @property
    def brightness(self) -> int:
        """Return brightness scaled from 0-100 to 0-255."""
        return round(self._intensity() * 255 / 100)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on or set brightness of the access point LED."""
        ha_brightness = kwargs.get(ATTR_BRIGHTNESS)
        intensity = (
            round(int(ha_brightness) * 100 / 255) if ha_brightness is not None else 100
        )
        await self.coordinator.api.set_brightness(self._ap_id, intensity)
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off the access point LED."""
        await self.coordinator.api.set_brightness(self._ap_id, 0)
        await self.coordinator.async_request_refresh()
