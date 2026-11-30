"""Constants for the Google WiFi integration."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "googlewifi"

CONF_EMAIL = "email"
CONF_TOKEN = "token"
CONF_MASTER_TOKEN = "master_token"
CONF_ANDROID_ID = "android_id"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_PRIORITIZATION_HOURS = "prioritization_hours"

DEFAULT_SCAN_INTERVAL = 60
MIN_SCAN_INTERVAL = 30
MAX_SCAN_INTERVAL = 600

DEFAULT_PRIORITIZATION_HOURS = 1
MIN_PRIORITIZATION_HOURS = 1
MAX_PRIORITIZATION_HOURS = 6

OAUTH_TOKEN_PREFIX = "oauth2_4/"

SERVICE_PRIORITIZE_DEVICE = "prioritize_device"
SERVICE_CLEAR_PRIORITIZATION = "clear_prioritization"
SERVICE_RESTART_SYSTEM = "restart_system"
SERVICE_RESTART_AP = "restart_ap"
SERVICE_RUN_SPEED_TEST = "run_speed_test"

ATTR_SYSTEM_ID = "system_id"
ATTR_DEVICE_ID = "device_id"
ATTR_AP_ID = "ap_id"
ATTR_DURATION_HOURS = "duration_hours"

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.LIGHT,
    Platform.SENSOR,
    Platform.SWITCH,
]
