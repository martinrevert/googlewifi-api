"""The Google WiFi integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import GoogleWifiApi
from .const import (
    CONF_ANDROID_ID,
    CONF_EMAIL,
    CONF_MASTER_TOKEN,
    DOMAIN,
    PLATFORMS,
)
from .coordinator import GoogleWifiDataUpdateCoordinator
from .entity import get_system_name
from .services import async_register_services, async_unregister_services

type GoogleWifiConfigEntry = ConfigEntry[GoogleWifiDataUpdateCoordinator]


async def async_setup_entry(
    hass: HomeAssistant, entry: GoogleWifiConfigEntry
) -> bool:
    """Set up Google WiFi from a config entry."""
    session = async_get_clientsession(hass)
    api = GoogleWifiApi(
        email=entry.data[CONF_EMAIL],
        master_token=entry.data[CONF_MASTER_TOKEN],
        android_id=entry.data[CONF_ANDROID_ID],
        session=session,
    )

    coordinator = GoogleWifiDataUpdateCoordinator(hass, api, entry)
    await coordinator.async_config_entry_first_refresh()

    device_registry = dr.async_get(hass)
    for system_id, system in (coordinator.data or {}).items():
        system_device = device_registry.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, system_id)},
            manufacturer="Google",
            model="Google / Nest WiFi System",
            name=get_system_name(system_id, system),
        )
        coordinator.system_device_ids[system_id] = system_device.id

    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    async_register_services(hass)
    return True


async def _async_update_listener(
    hass: HomeAssistant, entry: GoogleWifiConfigEntry
) -> None:
    """Reload integration when options are updated."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: GoogleWifiConfigEntry
) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        remaining = [
            e
            for e in hass.config_entries.async_entries(DOMAIN)
            if e.entry_id != entry.entry_id and e.runtime_data is not None
        ]
        if not remaining:
            async_unregister_services(hass)
    return unload_ok
