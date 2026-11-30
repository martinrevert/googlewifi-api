"""Services for the Google WiFi integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv

from .const import (
    ATTR_AP_ID,
    ATTR_DEVICE_ID,
    ATTR_DURATION_HOURS,
    ATTR_SYSTEM_ID,
    DEFAULT_PRIORITIZATION_HOURS,
    DOMAIN,
    MAX_PRIORITIZATION_HOURS,
    MIN_PRIORITIZATION_HOURS,
    SERVICE_CLEAR_PRIORITIZATION,
    SERVICE_PRIORITIZE_DEVICE,
    SERVICE_RESTART_AP,
    SERVICE_RESTART_SYSTEM,
    SERVICE_RUN_SPEED_TEST,
)
from .coordinator import GoogleWifiDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)

PRIORITIZE_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_SYSTEM_ID): cv.string,
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Optional(
            ATTR_DURATION_HOURS, default=DEFAULT_PRIORITIZATION_HOURS
        ): vol.All(
            vol.Coerce(int),
            vol.Range(min=MIN_PRIORITIZATION_HOURS, max=MAX_PRIORITIZATION_HOURS),
        ),
    }
)

SYSTEM_ONLY_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_SYSTEM_ID): cv.string,
    }
)

RESTART_AP_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_AP_ID): cv.string,
    }
)


def _get_coordinators(hass: HomeAssistant) -> list[GoogleWifiDataUpdateCoordinator]:
    """Return all active Google WiFi coordinators."""
    coordinators: list[GoogleWifiDataUpdateCoordinator] = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        coordinator = getattr(entry, "runtime_data", None)
        if isinstance(coordinator, GoogleWifiDataUpdateCoordinator):
            coordinators.append(coordinator)
    return coordinators


def _resolve_system(
    hass: HomeAssistant, system_id: str | None
) -> tuple[GoogleWifiDataUpdateCoordinator, str]:
    """Resolve coordinator and system_id, defaulting when only one system exists."""
    matches: list[tuple[GoogleWifiDataUpdateCoordinator, str]] = []
    for coordinator in _get_coordinators(hass):
        for sid in coordinator.data or {}:
            if system_id is None or sid == system_id:
                matches.append((coordinator, sid))

    if not matches:
        raise HomeAssistantError(
            f"Google WiFi system '{system_id}' not found."
            if system_id
            else "No Google WiFi systems are currently loaded."
        )
    if len(matches) > 1 and system_id is None:
        raise HomeAssistantError(
            "Multiple Google WiFi systems found; please specify 'system_id'."
        )
    return matches[0]


def _resolve_device_id(
    system_data: dict[str, Any], device_identifier: str
) -> str:
    """Resolve a station ID from exact ID or case-insensitive friendly name."""
    devices = system_data.get("devices") or {}
    if device_identifier in devices:
        return device_identifier

    needle = device_identifier.strip().casefold()
    for station_id, station in devices.items():
        friendly = str(station.get("friendlyName") or "").strip().casefold()
        if friendly and friendly == needle:
            return station_id

    return device_identifier


def _resolve_ap(
    hass: HomeAssistant, ap_id: str
) -> GoogleWifiDataUpdateCoordinator:
    """Find the coordinator that owns the given access point ID."""
    for coordinator in _get_coordinators(hass):
        for system in (coordinator.data or {}).values():
            if ap_id in (system.get("access_points") or {}):
                return coordinator
    raise HomeAssistantError(f"Google WiFi access point '{ap_id}' not found.")


def async_register_services(hass: HomeAssistant) -> None:
    """Register domain services for Google WiFi."""
    if hass.services.has_service(DOMAIN, SERVICE_PRIORITIZE_DEVICE):
        return

    async def handle_prioritize_device(call: ServiceCall) -> None:
        coordinator, system_id = _resolve_system(hass, call.data.get(ATTR_SYSTEM_ID))
        system_data = (coordinator.data or {}).get(system_id, {})
        device_id = _resolve_device_id(system_data, call.data[ATTR_DEVICE_ID])
        duration = call.data[ATTR_DURATION_HOURS]

        ok = await coordinator.api.prioritize_device(system_id, device_id, duration)
        if not ok:
            raise HomeAssistantError(
                f"Failed to prioritize device '{device_id}' on system '{system_id}'."
            )
        await coordinator.async_request_refresh()

    async def handle_clear_prioritization(call: ServiceCall) -> None:
        coordinator, system_id = _resolve_system(hass, call.data.get(ATTR_SYSTEM_ID))
        ok = await coordinator.api.clear_prioritization(system_id)
        if not ok:
            raise HomeAssistantError(
                f"Failed to clear prioritization on system '{system_id}'."
            )
        await coordinator.async_request_refresh()

    async def handle_restart_system(call: ServiceCall) -> None:
        coordinator, system_id = _resolve_system(hass, call.data.get(ATTR_SYSTEM_ID))
        ok = await coordinator.api.restart_system(system_id)
        if not ok:
            raise HomeAssistantError(
                f"Failed to restart Google WiFi system '{system_id}'."
            )

    async def handle_restart_ap(call: ServiceCall) -> None:
        ap_id = call.data[ATTR_AP_ID]
        coordinator = _resolve_ap(hass, ap_id)
        ok = await coordinator.api.restart_ap(ap_id)
        if not ok:
            raise HomeAssistantError(
                f"Failed to restart Google WiFi access point '{ap_id}'."
            )

    async def handle_run_speed_test(call: ServiceCall) -> None:
        coordinator, system_id = _resolve_system(hass, call.data.get(ATTR_SYSTEM_ID))
        await coordinator.api.run_speed_test(system_id)
        await coordinator.async_request_refresh()

    hass.services.async_register(
        DOMAIN,
        SERVICE_PRIORITIZE_DEVICE,
        handle_prioritize_device,
        schema=PRIORITIZE_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_CLEAR_PRIORITIZATION,
        handle_clear_prioritization,
        schema=SYSTEM_ONLY_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RESTART_SYSTEM,
        handle_restart_system,
        schema=SYSTEM_ONLY_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RESTART_AP,
        handle_restart_ap,
        schema=RESTART_AP_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RUN_SPEED_TEST,
        handle_run_speed_test,
        schema=SYSTEM_ONLY_SCHEMA,
    )


def async_unregister_services(hass: HomeAssistant) -> None:
    """Unregister Google WiFi services."""
    for service in (
        SERVICE_PRIORITIZE_DEVICE,
        SERVICE_CLEAR_PRIORITIZATION,
        SERVICE_RESTART_SYSTEM,
        SERVICE_RESTART_AP,
        SERVICE_RUN_SPEED_TEST,
    ):
        if hass.services.has_service(DOMAIN, service):
            hass.services.async_remove(DOMAIN, service)
