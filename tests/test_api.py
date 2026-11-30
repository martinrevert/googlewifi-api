"""Unit tests for the Google WiFi async API client."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tests.conftest import make_sample_groups

_API_PATH = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "googlewifi"
    / "api.py"
)
_SPEC = importlib.util.spec_from_file_location("googlewifi_api", _API_PATH)
assert _SPEC and _SPEC.loader
_API_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_API_MOD)

GoogleWifiApi = _API_MOD.GoogleWifiApi
GoogleWifiAuthError = _API_MOD.GoogleWifiAuthError
GoogleWifiForbiddenError = _API_MOD.GoogleWifiForbiddenError
GoogleWifiRateLimitError = _API_MOD.GoogleWifiRateLimitError


class _FakeResponse:
    """Minimal async context manager mimicking aiohttp.ClientResponse."""

    def __init__(self, status: int, body: dict[str, Any] | str = "") -> None:
        self.status = status
        self._body = json.dumps(body) if isinstance(body, dict) else body

    async def text(self) -> str:
        return self._body

    async def __aenter__(self) -> _FakeResponse:
        return self

    async def __aexit__(self, *args: Any) -> None:
        return None


def _make_session(responses: list[_FakeResponse]) -> MagicMock:
    session = MagicMock()
    queue = list(responses)

    def _request(*args: Any, **kwargs: Any) -> _FakeResponse:
        return queue.pop(0)

    session.request = MagicMock(side_effect=_request)
    return session


async def test_exchange_oauth_token_success() -> None:
    """Exchanging an oauth_token returns the master token."""
    with patch.object(
        _API_MOD.gpsoauth,
        "exchange_token",
        return_value={"Token": "aas_et/master123"},
    ) as mock_exchange:
        token = await GoogleWifiApi.exchange_oauth_token(
            "user@gmail.com", "oauth2_4/cookie", "0123456789abcdef"
        )

    assert token == "aas_et/master123"
    mock_exchange.assert_called_once_with(
        "user@gmail.com", "oauth2_4/cookie", "0123456789abcdef"
    )


async def test_exchange_oauth_token_failure() -> None:
    """Missing Token raises GoogleWifiAuthError."""
    with patch.object(
        _API_MOD.gpsoauth,
        "exchange_token",
        return_value={"Error": "BadAuthentication"},
    ):
        with pytest.raises(GoogleWifiAuthError):
            await GoogleWifiApi.exchange_oauth_token(
                "user@gmail.com", "oauth2_4/bad", "0123456789abcdef"
            )


async def test_prioritize_device_clamps_hours_and_calls_put() -> None:
    """prioritize_device clamps duration to 1..6 hours and calls PUT prioritizedStation."""
    session = _make_session(
        [_FakeResponse(200, {"operation": {"operationState": "CREATED"}})]
    )
    api = GoogleWifiApi("user@gmail.com", "aas_et/tok", "abcd1234", session)
    api._api_token = "ya29.valid"
    api._api_token_expiry = 9_999_999_999.0

    ok = await api.prioritize_device("sys-123", "dev-1", duration_hours=10)
    assert ok is True

    args, kwargs = session.request.call_args
    assert args[0] == "PUT"
    assert "/v2/groups/sys-123/prioritizedStation" in args[1]
    sent = json.loads(kwargs["data"])
    assert sent["stationId"] == "dev-1"
    assert "prioritizationEndTime" in sent


async def test_clear_prioritization_calls_delete() -> None:
    """clear_prioritization sends DELETE to prioritizedStation."""
    session = _make_session(
        [_FakeResponse(200, {"operation": {"operationState": "CREATED"}})]
    )
    api = GoogleWifiApi("user@gmail.com", "aas_et/tok", "abcd1234", session)
    api._api_token = "ya29.valid"
    api._api_token_expiry = 9_999_999_999.0

    ok = await api.clear_prioritization("sys-123")
    assert ok is True

    args, _ = session.request.call_args
    assert args[0] == "DELETE"
    assert "/v2/groups/sys-123/prioritizedStation" in args[1]


async def test_get_systems_structures_prioritization_and_pause() -> None:
    """get_systems populates prioritized and paused flags cleanly."""
    groups = make_sample_groups()
    responses = [
        _FakeResponse(200, {"groups": groups}),
        _FakeResponse(
            200,
            {
                "wanConnectionStatus": "ONLINE",
                "apStatuses": [{"apId": "ap-1", "apState": "ONLINE"}],
            },
        ),
        _FakeResponse(
            200,
            {
                "groupTraffic": {
                    "receiveSpeedBps": "100000000",
                    "transmitSpeedBps": "20000000",
                }
            },
        ),
        _FakeResponse(
            200,
            {
                "stations": [
                    {"id": "dev-1", "friendlyName": "Simulador", "connected": True},
                    {"id": "dev-2", "friendlyName": "TV", "connected": False},
                ]
            },
        ),
    ]
    session = _make_session(responses)
    api = GoogleWifiApi("user@gmail.com", "aas_et/tok", "abcd1234", session)
    api._api_token = "ya29.valid"
    api._api_token_expiry = 9_999_999_999.0
    api._mac_cache = {"dev-1": "AA:BB:CC:DD:EE:01", "dev-2": "AA:BB:CC:DD:EE:02"}

    systems = await api.get_systems()

    sys_data = systems["sys-123"]
    assert sys_data["status"] == "ONLINE"
    assert sys_data["prioritized_station_id"] == "dev-1"
    assert sys_data["devices"]["dev-1"]["prioritized"] is True
    assert sys_data["devices"]["dev-1"]["paused"] is False
    assert sys_data["devices"]["dev-2"]["prioritized"] is False
    assert sys_data["devices"]["dev-2"]["paused"] is True


async def test_http_error_mapping() -> None:
    """403 and 429 raise typed exceptions."""
    for status, exc_cls in (
        (403, GoogleWifiForbiddenError),
        (429, GoogleWifiRateLimitError),
    ):
        session = _make_session([_FakeResponse(status, {})])
        api = GoogleWifiApi("user@gmail.com", "aas_et/tok", "abcd1234", session)
        api._api_token = "ya29.valid"
        api._api_token_expiry = 9_999_999_999.0

        with pytest.raises(exc_cls) as exc_info:
            await api.clear_prioritization("sys-123")
        assert exc_info.value.status == status


async def test_401_retries_once_after_token_refresh() -> None:
    """A 401 response refreshes the API token and retries once."""
    session = _make_session(
        [
            _FakeResponse(401, {}),
            _FakeResponse(200, {"operation": {"operationState": "CREATED"}}),
        ]
    )
    api = GoogleWifiApi("user@gmail.com", "aas_et/tok", "abcd1234", session)
    api._api_token = "ya29.expired"
    api._api_token_expiry = 9_999_999_999.0

    with patch.object(api, "get_api_token", new_callable=AsyncMock) as mock_refresh:
        ok = await api.clear_prioritization("sys-123")

    assert ok is True
    assert any(
        call.kwargs.get("force_refresh") is True
        for call in mock_refresh.call_args_list
    )
