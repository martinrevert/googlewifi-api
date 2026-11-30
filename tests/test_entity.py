"""Unit tests for Google WiFi entity device_info via_device_id handling."""

from __future__ import annotations

import importlib
import sys
import types
from typing import Any


def _install_ha_stubs(*, supports_via_device_id: bool) -> dict[str, Any]:
    """Install lightweight Home Assistant module stubs for importing entity.py."""
    ha = types.ModuleType("homeassistant")
    const_mod = types.ModuleType("homeassistant.const")
    helpers = types.ModuleType("homeassistant.helpers")
    cv_mod = types.ModuleType("homeassistant.helpers.config_validation")
    dr_mod = types.ModuleType("homeassistant.helpers.device_registry")
    uc_mod = types.ModuleType("homeassistant.helpers.update_coordinator")
    ce_mod = types.ModuleType("homeassistant.config_entries")
    core_mod = types.ModuleType("homeassistant.core")
    exc_mod = types.ModuleType("homeassistant.exceptions")
    aiohttp_mod = types.ModuleType("homeassistant.helpers.aiohttp_client")

    class Platform:
        BINARY_SENSOR = "binary_sensor"
        BUTTON = "button"
        LIGHT = "light"
        SENSOR = "sensor"
        SWITCH = "switch"

    const_mod.Platform = Platform
    cv_mod.string = str
    cv_mod.positive_int = int

    class DeviceInfo(dict):
        """Lightweight DeviceInfo TypedDict stand-in."""

    if supports_via_device_id:

        class DeviceRegistry:
            def async_get_or_create(
                self,
                *,
                config_entry_id: str,
                identifiers: Any = None,
                via_device_id: str | None = None,
                **kwargs: Any,
            ) -> Any:
                return types.SimpleNamespace(id="reg-sys-123")

        def async_get_device_id_by_identifier(
            hass: Any, identifier: tuple[str, str], *, config_entry_id: str
        ) -> str | None:
            if identifier == ("googlewifi", "sys-123") and config_entry_id == "entry-1":
                return "resolved-sys-123"
            return None

        dr_mod.async_get_device_id_by_identifier = async_get_device_id_by_identifier
    else:

        class DeviceRegistry:
            def async_get_or_create(
                self,
                *,
                config_entry_id: str,
                identifiers: Any = None,
                via_device: tuple[str, str] | None = None,
                **kwargs: Any,
            ) -> Any:
                return types.SimpleNamespace(id="reg-sys-123")

    dr_mod.CONNECTION_NETWORK_MAC = "mac"
    dr_mod.DeviceInfo = DeviceInfo
    dr_mod.DeviceRegistry = DeviceRegistry
    dr_mod.async_get = lambda hass: DeviceRegistry()

    class CoordinatorEntity:
        def __class_getitem__(cls, _item: Any) -> type:
            return cls

        def __init__(self, coordinator: Any) -> None:
            self.coordinator = coordinator

        @property
        def available(self) -> bool:
            return True

    class DataUpdateCoordinator:
        def __class_getitem__(cls, _item: Any) -> type:
            return cls

        def __init__(self, hass: Any, logger: Any, **kwargs: Any) -> None:
            self.hass = hass
            self.config_entry = kwargs.get("config_entry")

    class UpdateFailed(Exception):
        pass

    uc_mod.CoordinatorEntity = CoordinatorEntity
    uc_mod.DataUpdateCoordinator = DataUpdateCoordinator
    uc_mod.UpdateFailed = UpdateFailed

    class ConfigEntry:
        def __class_getitem__(cls, _item: Any) -> type:
            return cls

    ce_mod.ConfigEntry = ConfigEntry
    core_mod.HomeAssistant = object
    core_mod.ServiceCall = object
    exc_mod.ConfigEntryAuthFailed = Exception
    exc_mod.HomeAssistantError = Exception
    aiohttp_mod.async_get_clientsession = lambda hass: None

    helpers.config_validation = cv_mod
    helpers.device_registry = dr_mod
    helpers.update_coordinator = uc_mod
    helpers.aiohttp_client = aiohttp_mod
    ha.const = const_mod
    ha.helpers = helpers
    ha.config_entries = ce_mod
    ha.core = core_mod
    ha.exceptions = exc_mod

    return {
        "homeassistant": ha,
        "homeassistant.const": const_mod,
        "homeassistant.helpers": helpers,
        "homeassistant.helpers.config_validation": cv_mod,
        "homeassistant.helpers.device_registry": dr_mod,
        "homeassistant.helpers.update_coordinator": uc_mod,
        "homeassistant.helpers.aiohttp_client": aiohttp_mod,
        "homeassistant.config_entries": ce_mod,
        "homeassistant.core": core_mod,
        "homeassistant.exceptions": exc_mod,
    }


def _load_entity_module(monkeypatch: Any, *, supports_via_device_id: bool) -> Any:
    stubs = _install_ha_stubs(supports_via_device_id=supports_via_device_id)
    for name, mod in stubs.items():
        monkeypatch.setitem(sys.modules, name, mod)
    for mod_name in list(sys.modules):
        if mod_name.startswith("custom_components.googlewifi"):
            monkeypatch.delitem(sys.modules, mod_name, raising=False)
    return importlib.import_module("custom_components.googlewifi.entity")


def test_device_info_uses_via_device_id_when_supported(
    monkeypatch: Any, sample_systems_data: dict[str, dict[str, Any]]
) -> None:
    """On HA 2026.8+, AP and client devices use via_device_id and never via_device."""
    entity_mod = _load_entity_module(monkeypatch, supports_via_device_id=True)

    coordinator = types.SimpleNamespace(
        hass=object(),
        data=sample_systems_data,
        config_entry=types.SimpleNamespace(entry_id="entry-1"),
        system_device_ids={"sys-123": "ha-device-id-123"},
    )

    ap_info = entity_mod.GoogleWifiAccessPointEntity(
        coordinator, "sys-123", "ap-1"
    ).device_info
    assert ap_info["via_device_id"] == "ha-device-id-123"
    assert "via_device" not in ap_info

    dev_info = entity_mod.GoogleWifiDeviceEntity(
        coordinator, "sys-123", "dev-1"
    ).device_info
    assert dev_info["via_device_id"] == "ha-device-id-123"
    assert "via_device" not in dev_info


def test_device_info_resolves_via_device_id_fallback(
    monkeypatch: Any, sample_systems_data: dict[str, dict[str, Any]]
) -> None:
    """If system_device_ids is not populated yet, fall back to dr lookup."""
    entity_mod = _load_entity_module(monkeypatch, supports_via_device_id=True)

    coordinator = types.SimpleNamespace(
        hass=object(),
        data=sample_systems_data,
        config_entry=types.SimpleNamespace(entry_id="entry-1"),
        system_device_ids={},
    )

    ap_info = entity_mod.GoogleWifiAccessPointEntity(
        coordinator, "sys-123", "ap-1"
    ).device_info
    assert ap_info["via_device_id"] == "resolved-sys-123"
    assert coordinator.system_device_ids["sys-123"] == "resolved-sys-123"
    assert "via_device" not in ap_info


def test_device_info_falls_back_to_legacy_via_device_on_older_ha(
    monkeypatch: Any, sample_systems_data: dict[str, dict[str, Any]]
) -> None:
    """On HA versions without via_device_id, preserve legacy via_device tuple."""
    entity_mod = _load_entity_module(monkeypatch, supports_via_device_id=False)

    coordinator = types.SimpleNamespace(
        hass=object(),
        data=sample_systems_data,
        config_entry=types.SimpleNamespace(entry_id="entry-1"),
        system_device_ids={},
    )

    ap_info = entity_mod.GoogleWifiAccessPointEntity(
        coordinator, "sys-123", "ap-1"
    ).device_info
    assert ap_info["via_device"] == ("googlewifi", "sys-123")
    assert "via_device_id" not in ap_info

    dev_info = entity_mod.GoogleWifiDeviceEntity(
        coordinator, "sys-123", "dev-1"
    ).device_info
    assert dev_info["via_device"] == ("googlewifi", "sys-123")
    assert "via_device_id" not in dev_info
