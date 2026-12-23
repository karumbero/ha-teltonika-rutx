"""Config flow: host + read-only user, optional TLS verification."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import RutxAuthError, RutxClient, RutxConnectionError, RutxEndpointError, RutxSSLError
from .const import (
    CONF_ALLOW_WRITE,
    CONF_USE_HTTPS,
    CONF_WRITE_PASSWORD,
    CONF_WRITE_USERNAME,
    DEFAULT_SCAN_INTERVAL,
    DEVICE_PATH,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)
from .parsers import nested, txt

_LOGGER = logging.getLogger(__name__)


class RutxConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the setup UI."""

    VERSION = 1

    def __init__(self) -> None:
        self._reauth_entry: ConfigEntry | None = None

    async def _validate(self, data: Mapping[str, Any]) -> dict[str, str]:
        session = async_get_clientsession(self.hass, verify_ssl=data[CONF_VERIFY_SSL])
        client = RutxClient(
            session,
            data[CONF_HOST],
            data[CONF_USERNAME],
            data[CONF_PASSWORD],
            use_https=data[CONF_USE_HTTPS],
        )
        try:
            await client.login()
            try:
                device = await client.get(DEVICE_PATH) or {}
            except RutxEndpointError:
                device = {}  # user may lack permission; setup still works
        finally:
            await client.logout()
        static = nested(device, "static") if isinstance(device, dict) else None
        static = static if isinstance(static, dict) else {}
        return {
            "serial": txt(nested(device, "mnfinfo", "serial")) or data[CONF_HOST],
            "title": txt(static.get("device_name")) or "Teltonika RUTX",
        }

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                info = await self._validate(user_input)
            except RutxAuthError:
                errors["base"] = "invalid_auth"
            except RutxSSLError:
                errors["base"] = "ssl_error"
            except RutxConnectionError:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error validating router")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(info["serial"])
                self._abort_if_unique_id_configured(updates=user_input)
                return self.async_create_entry(title=info["title"], data=user_input)

        defaults = user_input or {}
        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "192.168.1.1")): str,
                vol.Required(CONF_USERNAME, default=defaults.get(CONF_USERNAME, "")): str,
                vol.Required(CONF_PASSWORD): str,
                vol.Required(CONF_USE_HTTPS, default=defaults.get(CONF_USE_HTTPS, True)): bool,
                vol.Required(CONF_VERIFY_SSL, default=defaults.get(CONF_VERIFY_SSL, False)): bool,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        self._reauth_entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        assert self._reauth_entry is not None
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**self._reauth_entry.data, **user_input}
            try:
                await self._validate(data)
            except RutxAuthError:
                errors["base"] = "invalid_auth"
            except RutxConnectionError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(self._reauth_entry, data=data)
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_USERNAME, default=self._reauth_entry.data.get(CONF_USERNAME, "")
                ): str,
                vol.Required(CONF_PASSWORD): str,
            }
        )
        return self.async_show_form(step_id="reauth_confirm", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return RutxOptionsFlow()


class RutxOptionsFlow(OptionsFlow):
    """Polling interval and optional write access."""

    def __init__(self) -> None:
        self._options: dict[str, Any] = {}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            if not user_input[CONF_ALLOW_WRITE]:
                # Saving without the write keys also forgets the second password.
                return self.async_create_entry(data=user_input)
            self._options = user_input
            return await self.async_step_write()
        options = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                ): vol.All(vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL)),
                vol.Required(CONF_ALLOW_WRITE, default=options.get(CONF_ALLOW_WRITE, False)): bool,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)

    async def async_step_write(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the user with write permission and check that it can log in."""
        errors: dict[str, str] = {}
        options = self.config_entry.options
        if user_input is not None:
            username = user_input[CONF_WRITE_USERNAME]
            password = user_input.get(CONF_WRITE_PASSWORD)
            if not password and username == options.get(CONF_WRITE_USERNAME):
                password = options.get(CONF_WRITE_PASSWORD)  # left blank: keep it
            data = self.config_entry.data
            client = RutxClient(
                async_get_clientsession(self.hass, verify_ssl=data.get(CONF_VERIFY_SSL, False)),
                data[CONF_HOST],
                username,
                password or "",
                use_https=data.get(CONF_USE_HTTPS, True),
            )
            try:
                await client.login()
                await client.logout()
            except RutxAuthError:
                errors["base"] = "invalid_auth"
            except RutxConnectionError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(
                    data={
                        **self._options,
                        CONF_WRITE_USERNAME: username,
                        CONF_WRITE_PASSWORD: password,
                    }
                )
        schema = vol.Schema(
            {
                vol.Required(CONF_WRITE_USERNAME, default=options.get(CONF_WRITE_USERNAME, "")): str,
                vol.Optional(CONF_WRITE_PASSWORD): str,
            }
        )
        return self.async_show_form(step_id="write", data_schema=schema, errors=errors)
