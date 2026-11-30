"""Shared fixtures and lightweight Home Assistant stubs for unit tests."""

from __future__ import annotations

import datetime
from typing import Any

import pytest


def make_sample_groups() -> list[dict[str, Any]]:
    """Return a realistic Foyer /v2/groups response payload."""
    future = (
        datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=2)
    ).replace(microsecond=0).isoformat()
    return [
        {
            "id": "sys-123",
            "groupSettings": {
                "wlanSettings": {"privateSsid": "HomeMesh"},
                "lanSettings": {
                    "prioritizedStation": {
                        "stationId": "dev-1",
                        "prioritizationEndTime": future,
                    }
                },
                "familyHubSettings": {
                    "stationPolicies": [
                        {
                            "stationId": "dev-2",
                            "blockingPolicy": {
                                "expiryTimestamp": "1970-01-01T00:00:00Z"
                            },
                        }
                    ]
                },
            },
            "accessPoints": [
                {
                    "id": "ap-1",
                    "accessPointSettings": {
                        "accessPointOtherSettings": {"apName": "Living Room"},
                        "lightingSettings": {"intensity": 50},
                    },
                    "accessPointProperties": {
                        "hardwareType": "Nest Wifi Router",
                        "firmwareVersion": "14150.376.32",
                    },
                }
            ],
        }
    ]


@pytest.fixture
def sample_systems_data() -> dict[str, dict[str, Any]]:
    """Return structured coordinator data for entity and service tests."""
    future = (
        datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=2)
    ).replace(microsecond=0).isoformat()
    return {
        "sys-123": {
            "id": "sys-123",
            "status": "ONLINE",
            "groupSettings": {
                "wlanSettings": {"privateSsid": "HomeMesh"},
            },
            "groupTraffic": {
                "receiveSpeedBps": "125000000",
                "transmitSpeedBps": "25000000",
            },
            "prioritized_station_id": "dev-1",
            "prioritization_end_time": future,
            "access_points": {
                "ap-1": {
                    "id": "ap-1",
                    "status": "ONLINE",
                    "accessPointSettings": {
                        "accessPointOtherSettings": {"apName": "Living Room"},
                        "lightingSettings": {"intensity": 50},
                    },
                    "accessPointProperties": {
                        "hardwareType": "Nest Wifi Router",
                        "firmwareVersion": "14150.376.32",
                    },
                }
            },
            "devices": {
                "dev-1": {
                    "id": "dev-1",
                    "friendlyName": "Simulador",
                    "friendlyType": "Desktop",
                    "connected": True,
                    "paused": False,
                    "prioritized": True,
                    "macAddress": "AA:BB:CC:DD:EE:01",
                },
                "dev-2": {
                    "id": "dev-2",
                    "friendlyName": "TV",
                    "friendlyType": "TV",
                    "connected": False,
                    "paused": True,
                    "prioritized": False,
                    "macAddress": "AA:BB:CC:DD:EE:02",
                },
            },
        }
    }
