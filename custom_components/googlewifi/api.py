"""Async Google WiFi / Nest WiFi API client for Home Assistant."""

from __future__ import annotations

import asyncio
import datetime
import json
import logging
import time
from typing import Any

import aiohttp
import gpsoauth

_LOGGER = logging.getLogger(__name__)

FOYER_BASE_URL = "https://googlehomefoyer-pa.googleapis.com/v2"
OAUTH_SERVICE = "oauth2:https://www.googleapis.com/auth/accesspoints"
GOOGLE_HOME_APP = "com.google.android.apps.chromecast.app"
GOOGLE_HOME_CLIENT_SIG = "24bb24c05e47e0aefa68a58a766179d9b613a600"
TOKEN_REFRESH_MARGIN = 300
GPSOAUTH_TIMEOUT = 30
HTTP_TIMEOUT = aiohttp.ClientTimeout(total=30)
OPERATION_POLL_INTERVAL = 1.5
OPERATION_MAX_POLLS = 20


def _parse_iso_datetime(value: str | None) -> datetime.datetime | None:
    """Parse an ISO-8601 timestamp string into a timezone-aware datetime."""
    if not value:
        return None
    try:
        normalized = value.replace("Z", "+00:00")
        parsed = datetime.datetime.fromisoformat(normalized)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=datetime.timezone.utc)
        return parsed
    except ValueError:
        return None


class GoogleWifiException(Exception):
    """Base exception for Google WiFi API errors."""

    def __init__(self, message: str = "", status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class GoogleWifiAuthError(GoogleWifiException):
    """Stored Google credentials were rejected; re-authentication required."""


class GoogleWifiForbiddenError(GoogleWifiException):
    """Foyer rejected the request with HTTP 403."""


class GoogleWifiRateLimitError(GoogleWifiException):
    """Foyer rate limited the request with HTTP 429."""


class GoogleWifiApi:
    """Async client for the Google Home Foyer WiFi API."""

    def __init__(
        self,
        email: str,
        master_token: str,
        android_id: str,
        session: aiohttp.ClientSession,
        oauth_service: str = OAUTH_SERVICE,
    ) -> None:
        """Initialize the Google WiFi API client."""
        self._session = session
        self._email = email
        self._master_token = master_token
        self._android_id = android_id
        self._oauth_service = oauth_service
        self._api_token: str | None = None
        self._api_token_expiry: float = 0.0
        self._mac_cache: dict[str, str] = {}

    @staticmethod
    async def exchange_oauth_token(
        email: str, oauth_token: str, android_id: str
    ) -> str:
        """Exchange an EmbeddedSetup oauth_token (oauth2_4/...) for a master token."""

        def _exchange() -> Any:
            return gpsoauth.exchange_token(email, oauth_token, android_id)

        try:
            response = await asyncio.wait_for(
                asyncio.to_thread(_exchange), GPSOAUTH_TIMEOUT
            )
        except asyncio.TimeoutError as error:
            raise ConnectionError(
                f"Timed out contacting Google authentication: {error}"
            ) from error
        except Exception as error:
            if error.__class__.__module__.startswith("requests"):
                raise ConnectionError(
                    f"Could not reach Google authentication: {error}"
                ) from error
            raise GoogleWifiAuthError(
                f"Could not exchange oauth_token: {error}"
            ) from error

        if not isinstance(response, dict):
            raise GoogleWifiAuthError("Malformed response from Google authentication")

        master_token = response.get("Token")
        if not master_token:
            err = response.get("Error") or response.get("error") or "unknown error"
            raise GoogleWifiAuthError(
                f"Google did not return a master token: {err}"
            )

        return str(master_token)

    def _auth_headers(self) -> dict[str, str]:
        """Return authorization headers for Foyer API calls."""
        return {
            "Authorization": f"Bearer {self._api_token}",
            "Content-Type": "application/json; charset=utf-8",
        }

    @staticmethod
    def _check_status(status: int) -> None:
        """Raise typed exceptions on HTTP error status codes."""
        if status == 401:
            raise GoogleWifiAuthError(
                f"Foyer authorization failed (HTTP {status})", status=status
            )
        if status == 403:
            raise GoogleWifiForbiddenError(
                f"Foyer request forbidden (HTTP {status})", status=status
            )
        if status == 429:
            raise GoogleWifiRateLimitError(
                f"Foyer rate limited the request (HTTP {status})", status=status
            )
        if status >= 400:
            raise GoogleWifiException(
                f"Foyer API returned HTTP {status}", status=status
            )

    async def _request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        json_payload: dict[str, Any] | None = None,
        retry_auth: bool = True,
    ) -> dict[str, Any]:
        """Execute an authenticated HTTP request against the Foyer API."""
        await self.get_api_token()
        headers = self._auth_headers()
        data = json.dumps(json_payload) if json_payload is not None else None

        try:
            async with self._session.request(
                method,
                url,
                headers=headers,
                params=params,
                data=data,
                timeout=HTTP_TIMEOUT,
            ) as resp:
                if resp.status == 401 and retry_auth:
                    await self.get_api_token(force_refresh=True)
                    return await self._request(
                        method,
                        url,
                        params=params,
                        json_payload=json_payload,
                        retry_auth=False,
                    )
                self._check_status(resp.status)
                text = await resp.text()
        except (aiohttp.ClientError, asyncio.TimeoutError) as error:
            raise ConnectionError(f"Error communicating with Google WiFi API: {error}") from error

        if not text:
            return {}
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as error:
            raise GoogleWifiException(f"Invalid JSON from Google WiFi API: {error}") from error

        return parsed if isinstance(parsed, dict) else {}

    async def get_api_token(self, force_refresh: bool = False) -> bool:
        """Mint or refresh the scoped API token via Google Play Services OAuth."""
        if (
            not force_refresh
            and self._api_token
            and self._api_token_expiry - TOKEN_REFRESH_MARGIN > time.time()
        ):
            return True

        def _oauth() -> Any:
            return gpsoauth.perform_oauth(
                self._email,
                self._master_token,
                self._android_id,
                service=self._oauth_service,
                app=GOOGLE_HOME_APP,
                client_sig=GOOGLE_HOME_CLIENT_SIG,
            )

        try:
            response = await asyncio.wait_for(
                asyncio.to_thread(_oauth), GPSOAUTH_TIMEOUT
            )
        except asyncio.TimeoutError as error:
            raise ConnectionError(
                f"Timed out contacting Google authentication: {error}"
            ) from error
        except Exception as error:
            raise ConnectionError(
                f"Google authentication token request failed: {error}"
            ) from error

        if not isinstance(response, dict):
            raise ConnectionError("Malformed response from Google authentication")

        error = response.get("Error") or response.get("error")
        if isinstance(error, str) and error.casefold() == "badauthentication":
            raise GoogleWifiAuthError("Google rejected the stored master token")

        token = response.get("Auth")
        if not token:
            raise GoogleWifiAuthError(
                f"Google did not return an access token: {error or 'unknown error'}"
            )

        try:
            lifetime = int(response.get("ExpiresInDurationSec", 3600))
        except (TypeError, ValueError):
            lifetime = 3600

        self._api_token = str(token)
        self._api_token_expiry = time.time() + max(lifetime, 0)
        return True

    async def connect(self) -> bool:
        """Authenticate to Google WiFi services."""
        await self.get_api_token()
        return bool(self._api_token)

    async def async_validate_connection(self) -> list[dict[str, Any]]:
        """Validate credentials and return raw groups list quickly."""
        response = await self._request(
            "GET",
            f"{FOYER_BASE_URL}/groups",
            params={"prettyPrint": "false"},
        )
        groups = response.get("groups")
        if not isinstance(groups, list):
            return []
        return groups

    async def get_systems(self) -> dict[str, dict[str, Any]]:
        """Fetch and structure all Google WiFi systems, APs, and devices."""
        response = await self._request(
            "GET",
            f"{FOYER_BASE_URL}/groups",
            params={"prettyPrint": "false"},
        )
        groups = response.get("groups")
        if not groups:
            raise GoogleWifiException("Failed to retrieve Google WiFi systems.")

        return await self._structure_systems(groups)

    async def get_devices(self, system_id: str) -> dict[str, Any]:
        """Retrieve stations list for a system."""
        return await self._request(
            "GET",
            f"{FOYER_BASE_URL}/groups/{system_id}/stations",
            params={"prettyPrint": "false"},
        )

    async def get_status(self, system_id: str) -> dict[str, Any]:
        """Retrieve status payload for a system."""
        return await self._request(
            "GET",
            f"{FOYER_BASE_URL}/groups/{system_id}/status",
            params={"prettyPrint": "false"},
        )

    async def get_realtime_metrics(self, system_id: str) -> dict[str, Any]:
        """Retrieve real-time traffic metrics for a system."""
        return await self._request(
            "GET",
            f"{FOYER_BASE_URL}/groups/{system_id}/realtimeMetrics",
            params={"prettyPrint": "false"},
        )

    async def _structure_systems(
        self, groups: list[dict[str, Any]]
    ) -> dict[str, dict[str, Any]]:
        """Normalize raw Foyer payloads into a structured dictionary keyed by system ID."""
        systems: dict[str, dict[str, Any]] = {}
        now_utc = datetime.datetime.now(datetime.timezone.utc)

        for raw_system in groups:
            system_id = raw_system["id"]
            system: dict[str, Any] = dict(raw_system)

            system_status, system_metrics, devices_list = await asyncio.gather(
                self.get_status(system_id),
                self.get_realtime_metrics(system_id),
                self.get_devices(system_id),
            )

            system["status"] = system_status.get("wanConnectionStatus", "UNKNOWN")
            system["groupTraffic"] = system_metrics.get("groupTraffic")

            group_settings = raw_system.get("groupSettings") or {}

            # Active prioritization info
            lan_settings = group_settings.get("lanSettings") or {}
            prioritized_info = lan_settings.get("prioritizedStation") or {}
            prioritized_id: str | None = prioritized_info.get("stationId")
            prioritized_end_str: str | None = prioritized_info.get(
                "prioritizationEndTime"
            )
            prioritized_end = _parse_iso_datetime(prioritized_end_str)
            if prioritized_id and prioritized_end and prioritized_end <= now_utc:
                prioritized_id = None
                prioritized_end_str = None

            system["prioritized_station_id"] = prioritized_id
            system["prioritization_end_time"] = prioritized_end_str

            # Blocking policies
            blocking_policies: dict[str, dict[str, Any]] = {}
            family_hub = group_settings.get("familyHubSettings") or {}
            for policy in family_hub.get("stationPolicies") or []:
                station_id = policy.get("stationId")
                if station_id:
                    blocking_policies[station_id] = policy

            # Access points
            ap_status_map = {
                ap["apId"]: ap
                for ap in system_status.get("apStatuses") or []
                if "apId" in ap
            }
            access_points: dict[str, dict[str, Any]] = {}
            for raw_ap in raw_system.get("accessPoints") or []:
                ap_id = raw_ap["id"]
                ap_copy = dict(raw_ap)
                ap_copy["status"] = ap_status_map.get(ap_id, {}).get(
                    "apState", "UNKNOWN"
                )
                access_points[ap_id] = ap_copy
            system["access_points"] = access_points

            # Connected / known stations
            devices: dict[str, dict[str, Any]] = {}
            unknown_mac_ids: list[str] = []
            for raw_device in devices_list.get("stations") or []:
                device_id = raw_device["id"]
                device = dict(raw_device)

                device_paused = False
                policy = blocking_policies.get(device_id)
                if policy:
                    expiry_str = (policy.get("blockingPolicy") or {}).get(
                        "expiryTimestamp"
                    )
                    expiry_dt = _parse_iso_datetime(expiry_str)
                    if expiry_dt and (
                        expiry_dt > now_utc or expiry_dt.timestamp() == 0
                    ):
                        device_paused = True

                device["paused"] = device_paused
                device["prioritized"] = device_id == prioritized_id

                if device_id in self._mac_cache:
                    device["macAddress"] = self._mac_cache[device_id]
                else:
                    unknown_mac_ids.append(device_id)

                devices[device_id] = device

            # Fetch MAC addresses only for stations we haven't cached yet
            if unknown_mac_ids:
                try:
                    sensitive_info = await self.get_sensitive_info(
                        system_id, unknown_mac_ids
                    )
                    for item in sensitive_info:
                        sid = item.get("stationId")
                        mac = item.get("macAddress")
                        if sid and mac:
                            self._mac_cache[sid] = mac
                            if sid in devices:
                                devices[sid]["macAddress"] = mac
                except Exception as err:  # noqa: BLE001
                    _LOGGER.debug(
                        "Skipping sensitiveInfo lookup for system %s: %s",
                        system_id,
                        err,
                    )

            for metric in system_metrics.get("stationMetrics") or []:
                station = metric.get("station") or {}
                sid = station.get("id")
                if sid and sid in devices:
                    devices[sid]["traffic"] = metric.get("traffic") or {}

            system["devices"] = devices
            systems[system_id] = system

        return systems

    async def pause_device(
        self, system_id: str, device_id: str, pause_state: bool
    ) -> bool:
        """Pause or unpause a specific device."""
        response = await self._request(
            "PUT",
            f"{FOYER_BASE_URL}/groups/{system_id}/stationBlocking",
            params={"prettyPrint": "false"},
            json_payload={
                "blocked": str(pause_state).lower(),
                "stationId": device_id,
            },
        )
        return (response.get("operation") or {}).get("operationState") == "CREATED"

    async def prioritize_device(
        self, system_id: str, device_id: str, duration_hours: int = 1
    ) -> bool:
        """Prioritize a device for 1 to 6 hours."""
        hours = max(1, min(6, int(duration_hours)))
        end_time = (
            datetime.datetime.now(datetime.timezone.utc)
            + datetime.timedelta(hours=hours)
        ).replace(microsecond=0)

        response = await self._request(
            "PUT",
            f"{FOYER_BASE_URL}/groups/{system_id}/prioritizedStation",
            params={"prettyPrint": "false"},
            json_payload={
                "stationId": device_id,
                "prioritizationEndTime": end_time.isoformat(),
            },
        )
        return (response.get("operation") or {}).get("operationState") == "CREATED"

    async def clear_prioritization(self, system_id: str) -> bool:
        """Clear any active device prioritization on a system."""
        response = await self._request(
            "DELETE",
            f"{FOYER_BASE_URL}/groups/{system_id}/prioritizedStation",
            params={"prettyPrint": "false"},
        )
        return (response.get("operation") or {}).get("operationState") == "CREATED"

    async def set_brightness(self, ap_id: str, brightness: int) -> bool:
        """Set access point status light brightness (0-100)."""
        intensity = max(0, min(100, int(brightness)))
        response = await self._request(
            "PUT",
            f"{FOYER_BASE_URL}/accesspoints/{ap_id}/lighting",
            params={"prettyPrint": "false"},
            json_payload={"automatic": False, "intensity": intensity},
        )
        return (response.get("operation") or {}).get("operationState") == "CREATED"

    async def restart_ap(self, ap_id: str) -> bool:
        """Restart a specific access point."""
        response = await self._request(
            "POST",
            f"{FOYER_BASE_URL}/accesspoints/{ap_id}/reboot",
            params={"prettyPrint": "false"},
            json_payload={},
        )
        return (response.get("operation") or {}).get("operationState") == "CREATED"

    async def restart_system(self, system_id: str) -> bool:
        """Restart the entire Google WiFi system."""
        response = await self._request(
            "POST",
            f"{FOYER_BASE_URL}/groups/{system_id}/reboot",
            params={"prettyPrint": "false"},
            json_payload={},
        )
        return (response.get("operation") or {}).get("operationState") == "CREATED"

    async def check_operation(self, operation_id: str) -> dict[str, Any]:
        """Check status of an async Foyer operation."""
        return await self._request(
            "GET",
            f"{FOYER_BASE_URL}/operations/{operation_id}",
            params={"prettyPrint": "false"},
        )

    async def get_sensitive_info(
        self, system_id: str, station_ids: list[str]
    ) -> list[dict[str, Any]]:
        """Retrieve sensitive info (MAC addresses) for stations."""
        start_resp = await self._request(
            "POST",
            f"{FOYER_BASE_URL}/groups/{system_id}/stations/operations/sensitiveInfo",
            params={"prettyPrint": "false"},
            json_payload={"stationIds": station_ids},
        )
        operation_id = (start_resp.get("operation") or {}).get("operationId")
        if not operation_id:
            return []

        for _ in range(OPERATION_MAX_POLLS):
            status_resp = await self.check_operation(operation_id)
            if status_resp.get("operationState") == "DONE":
                results = await self._request(
                    "GET",
                    f"{FOYER_BASE_URL}/operations/{operation_id}/sensitiveInfo",
                    params={"prettyPrint": "false"},
                )
                return list(results.get("stationSensitiveInfos") or [])
            await asyncio.sleep(OPERATION_POLL_INTERVAL)

        return []

    async def run_speed_test(self, system_id: str) -> dict[str, Any]:
        """Run a WAN speed test and return the latest result."""
        start_resp = await self._request(
            "POST",
            f"{FOYER_BASE_URL}/groups/{system_id}/wanSpeedTest",
            params={"prettyPrint": "false"},
            json_payload={},
        )
        operation_id = (start_resp.get("operation") or {}).get("operationId")
        if not operation_id:
            raise GoogleWifiException("Failed to start WAN speed test")

        for _ in range(40):
            status_resp = await self.check_operation(operation_id)
            if status_resp.get("operationState") == "DONE":
                results_resp = await self._request(
                    "GET",
                    f"{FOYER_BASE_URL}/groups/{system_id}/speedTestResults",
                    params={"prettyPrint": "false", "maxResultCount": 1},
                )
                results = results_resp.get("speedTestResults") or []
                return results[0] if results else {}
            await asyncio.sleep(3)

        raise GoogleWifiException("WAN speed test timed out")
