"""Config flow for Google WiFi integration."""

from __future__ import annotations

from collections.abc import Mapping
import logging
import secrets
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import GoogleWifiApi, GoogleWifiAuthError, GoogleWifiException
from .const import (
    CONF_ANDROID_ID,
    CONF_EMAIL,
    CONF_MASTER_TOKEN,
    CONF_PRIORITIZATION_HOURS,
    CONF_SCAN_INTERVAL,
    CONF_TOKEN,
    DEFAULT_PRIORITIZATION_HOURS,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_PRIORITIZATION_HOURS,
    MAX_SCAN_INTERVAL,
    MIN_PRIORITIZATION_HOURS,
    MIN_SCAN_INTERVAL,
    OAUTH_TOKEN_PREFIX,
)

_LOGGER = logging.getLogger(__name__)


def _build_credentials_schema(
    default_email: str = "",
    default_android_id: str = "",
    include_email: bool = True,
) -> vol.Schema:
    """Build the voluptuous schema for token entry."""
    fields: dict[Any, Any] = {}
    if include_email:
        fields[vol.Required(CONF_EMAIL, default=default_email)] = TextSelector(
            TextSelectorConfig(type=TextSelectorType.EMAIL, autocomplete="email")
        )
    fields[vol.Required(CONF_TOKEN)] = TextSelector(
        TextSelectorConfig(type=TextSelectorType.PASSWORD, multiline=False)
    )
    fields[vol.Optional(CONF_ANDROID_ID, default=default_android_id)] = TextSelector(
        TextSelectorConfig(type=TextSelectorType.TEXT)
    )
    return vol.Schema(fields)


async def _validate_and_resolve_credentials(
    hass: Any,
    email: str,
    raw_token: str,
    android_id: str | None,
) -> dict[str, str]:
    """Exchange oauth_token if needed and verify access to Google WiFi."""
    clean_email = email.strip()
    clean_token = raw_token.strip()
    resolved_android_id = (android_id or "").strip() or secrets.token_hex(8)

    if clean_token.startswith(OAUTH_TOKEN_PREFIX):
        master_token = await GoogleWifiApi.exchange_oauth_token(
            clean_email, clean_token, resolved_android_id
        )
    else:
        master_token = clean_token

    session = async_get_clientsession(hass)
    api = GoogleWifiApi(
        email=clean_email,
        master_token=master_token,
        android_id=resolved_android_id,
        session=session,
    )
    groups = await api.async_validate_connection()
    if not groups:
        raise NoSystemsFoundError("No Google WiFi systems found on this account")

    return {
        CONF_EMAIL: clean_email,
        CONF_MASTER_TOKEN: master_token,
        CONF_ANDROID_ID: resolved_android_id,
    }


class NoSystemsFoundError(GoogleWifiException):
    """Raised when the authenticated account has no Google WiFi systems."""


class GoogleWifiConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Google WiFi."""

    VERSION = 1

    _reauth_entry: ConfigEntry | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow handler."""
        return GoogleWifiOptionsFlowHandler()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial setup step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                resolved = await _validate_and_resolve_credentials(
                    self.hass,
                    user_input[CONF_EMAIL],
                    user_input[CONF_TOKEN],
                    user_input.get(CONF_ANDROID_ID),
                )
            except GoogleWifiAuthError:
                errors["base"] = "invalid_auth"
            except NoSystemsFoundError:
                errors["base"] = "no_systems"
            except (ConnectionError, GoogleWifiException):
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error during Google WiFi setup")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(resolved[CONF_EMAIL].lower())
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"Google WiFi ({resolved[CONF_EMAIL]})",
                    data=resolved,
                )

        return self.async_show_form(
            step_id="user",
            data_schema=_build_credentials_schema(
                default_email=(user_input or {}).get(CONF_EMAIL, ""),
                default_android_id=(user_input or {}).get(CONF_ANDROID_ID, ""),
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start re-authentication when the master token is rejected."""
        self._reauth_entry = self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm re-authentication with a fresh token."""
        assert self._reauth_entry is not None
        errors: dict[str, str] = {}
        email = self._reauth_entry.data[CONF_EMAIL]
        default_android_id = self._reauth_entry.data.get(CONF_ANDROID_ID, "")

        if user_input is not None:
            try:
                resolved = await _validate_and_resolve_credentials(
                    self.hass,
                    email,
                    user_input[CONF_TOKEN],
                    user_input.get(CONF_ANDROID_ID) or default_android_id,
                )
            except GoogleWifiAuthError:
                errors["base"] = "invalid_auth"
            except NoSystemsFoundError:
                errors["base"] = "no_systems"
            except (ConnectionError, GoogleWifiException):
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error during Google WiFi reauth")
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(
                    self._reauth_entry,
                    data_updates=resolved,
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            description_placeholders={"email": email},
            data_schema=_build_credentials_schema(
                default_android_id=(user_input or {}).get(
                    CONF_ANDROID_ID, default_android_id
                ),
                include_email=False,
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Allow updating credentials from the integration card."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                resolved = await _validate_and_resolve_credentials(
                    self.hass,
                    user_input[CONF_EMAIL],
                    user_input[CONF_TOKEN],
                    user_input.get(CONF_ANDROID_ID) or entry.data.get(CONF_ANDROID_ID),
                )
            except GoogleWifiAuthError:
                errors["base"] = "invalid_auth"
            except NoSystemsFoundError:
                errors["base"] = "no_systems"
            except (ConnectionError, GoogleWifiException):
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error during Google WiFi reconfigure")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(resolved[CONF_EMAIL].lower())
                self._abort_if_unique_id_mismatch()
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates=resolved,
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_build_credentials_schema(
                default_email=(user_input or {}).get(
                    CONF_EMAIL, entry.data.get(CONF_EMAIL, "")
                ),
                default_android_id=(user_input or {}).get(
                    CONF_ANDROID_ID, entry.data.get(CONF_ANDROID_ID, "")
                ),
            ),
            errors=errors,
        )


class GoogleWifiOptionsFlowHandler(OptionsFlow):
    """Handle Google WiFi integration options."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage polling interval and default prioritization duration."""
        if user_input is not None:
            return self.async_create_entry(
                title="",
                data={
                    CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL]),
                    CONF_PRIORITIZATION_HOURS: int(
                        user_input[CONF_PRIORITIZATION_HOURS]
                    ),
                },
            )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=self.config_entry.options.get(
                        CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
                    ),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=MIN_SCAN_INTERVAL,
                        max=MAX_SCAN_INTERVAL,
                        step=10,
                        unit_of_measurement="s",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_PRIORITIZATION_HOURS,
                    default=self.config_entry.options.get(
                        CONF_PRIORITIZATION_HOURS, DEFAULT_PRIORITIZATION_HOURS
                    ),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=MIN_PRIORITIZATION_HOURS,
                        max=MAX_PRIORITIZATION_HOURS,
                        step=1,
                        unit_of_measurement="h",
                        mode=NumberSelectorMode.SLIDER,
                    )
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
