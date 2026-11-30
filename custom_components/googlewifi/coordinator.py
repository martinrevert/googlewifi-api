"""DataUpdateCoordinator for Google WiFi."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    GoogleWifiApi,
    GoogleWifiAuthError,
    GoogleWifiException,
    GoogleWifiForbiddenError,
    GoogleWifiRateLimitError,
)
from .const import (
    CONF_PRIORITIZATION_HOURS,
    CONF_SCAN_INTERVAL,
    DEFAULT_PRIORITIZATION_HOURS,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


class GoogleWifiDataUpdateCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    """Coordinator to fetch Google WiFi systems, APs, and devices."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        api: GoogleWifiApi,
        entry: ConfigEntry,
    ) -> None:
        """Initialize the coordinator."""
        scan_interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        self.api = api
        self.system_device_ids: dict[str, str] = {}

    @property
    def default_prioritization_hours(self) -> int:
        """Return configured default prioritization duration in hours."""
        return int(
            self.config_entry.options.get(
                CONF_PRIORITIZATION_HOURS, DEFAULT_PRIORITIZATION_HOURS
            )
        )

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        """Fetch data from Google WiFi API."""
        try:
            return await self.api.get_systems()
        except GoogleWifiAuthError as err:
            raise ConfigEntryAuthFailed(
                "Google WiFi authentication failed; please re-authenticate."
            ) from err
        except GoogleWifiRateLimitError as err:
            raise UpdateFailed(f"Google WiFi rate limited: {err}") from err
        except GoogleWifiForbiddenError as err:
            raise UpdateFailed(f"Google WiFi request forbidden: {err}") from err
        except (GoogleWifiException, ConnectionError) as err:
            raise UpdateFailed(f"Error communicating with Google WiFi: {err}") from err
