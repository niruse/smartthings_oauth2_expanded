"""Config flow for SmartThings OAuth2.

Setup needs no SmartThings CLI, no browser URL to build and no curl:

* **Use the SmartThings integration** (offered when Home Assistant's own SmartThings integration is
  set up): nothing to enter. Its token and live status are used.
* **Automatic login**: paste a SmartThings Personal Access Token. This creates an OAuth app in the
  account (as the official integration does), then opens the SmartThings login; the refresh token
  comes back to Home Assistant by itself. The Personal Access Token is used once and never stored.
* **Manual**: client ID, client secret and refresh token, as before.

Secrets go in password fields and are kept only in the config entry / private storage.

Configure (options): the exclude list -- devices picked by name (with their MAC, to tell look-alikes
apart), plus words that leave out any device whose name has one, now or added later.
"""
import logging
from typing import Any
from uuid import uuid4

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.config_entry_oauth2_flow import (
    AbstractOAuth2FlowHandler,
    LocalOAuth2Implementation,
    async_get_redirect_uri,
)
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_DETAILED_LOGS,
    CONF_EVENT_STREAM,
    CONF_EXCLUDE_DEVICES,
    CONF_EXCLUDE_NAMES,
    CONF_OAUTH_CLIENT_ID,
    CONF_OAUTH_CLIENT_SECRET,
    CONF_SEED_REFRESH_TOKEN,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

SECRET = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
MANUAL_SCHEMA = vol.Schema({
    vol.Required(CONF_OAUTH_CLIENT_ID): str,
    vol.Required(CONF_OAUTH_CLIENT_SECRET): SECRET,
    vol.Required(CONF_SEED_REFRESH_TOKEN): SECRET,
})

API = "https://api.smartthings.com"
AUTHORIZE_URL = API + "/oauth/authorize"
TOKEN_URL = "https://auth-global.api.smartthings.com/oauth/token"
PAT_URL = "https://account.smartthings.com/tokens"
PLANS_URL = "https://developer.smartthings.com/console/service-integrations/manage-plans"
SCOPES = ["r:devices:*", "w:devices:*", "x:devices:*", "r:locations:*"]
APP_PREFIX = "ha-smartthings-oauth2-"
APP_PATHS = ("/smartapps", "/v1/apps")
CONF_PAT = "pat_token"
TITLE = "SmartThings OAuth2"


def _official_loaded(hass) -> bool:
    return any(e.state is config_entries.ConfigEntryState.LOADED
               for e in hass.config_entries.async_entries("smartthings"))


class _SmartThingsAuth(LocalOAuth2Implementation):
    """The OAuth app just created; SmartThings wants the client secret in Basic auth."""

    token_auth_method = "client_secret_basic"

    @property
    def name(self) -> str:
        return "SmartThings"

    @property
    def extra_authorize_data(self) -> dict:
        return {"scope": " ".join(SCOPES)}


class _PatError(Exception):
    """reason is a key of config.error"""


class SmartThingsOAuth2ConfigFlow(AbstractOAuth2FlowHandler, domain=DOMAIN):
    """Handle a config flow for SmartThings OAuth2."""

    DOMAIN = DOMAIN
    VERSION = 1

    @property
    def logger(self) -> logging.Logger:
        return _LOGGER

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return ExcludeOptionsFlow()

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        options = ["pat", "manual"]
        if _official_loaded(self.hass):
            options.insert(0, "official")
        return self.async_show_menu(step_id="user", menu_options=options)

    # --- 1. borrow Home Assistant's SmartThings integration ------------------------------------

    async def async_step_official(self, user_input=None):
        if not _official_loaded(self.hass):
            return self.async_abort(reason="official_missing")
        await self.async_set_unique_id(DOMAIN)
        return self.async_create_entry(title=TITLE, data={})

    # --- 2. automatic login: PAT -> OAuth app -> SmartThings login -----------------------------

    async def async_step_pat(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                client_id, client_secret = await self._async_create_app(user_input[CONF_PAT].strip())
            except _PatError as err:
                errors["base"] = str(err)
            else:
                self.flow_impl = _SmartThingsAuth(self.hass, DOMAIN, client_id, client_secret,
                                                  AUTHORIZE_URL, TOKEN_URL)
                self.async_register_implementation(self.hass, self.flow_impl)
                return await self.async_step_auth()
        return self.async_show_form(
            step_id="pat",
            data_schema=vol.Schema({vol.Required(CONF_PAT): SECRET}),
            errors=errors,
            description_placeholders={"token_url": PAT_URL, "plans_url": PLANS_URL},
        )

    async def _async_create_app(self, pat: str) -> tuple[str, str]:
        """Create an API-only SmartApp with OAuth (what `smartthings apps:create` did by hand)."""
        try:
            redirect_uri = async_get_redirect_uri(self.hass)
        except RuntimeError as err:
            raise _PatError("no_url") from err
        body = {
            "appName": APP_PREFIX + uuid4().hex[:12],
            "displayName": "Home Assistant (SmartThings OAuth2)",
            "description": self.hass.config.location_name or "Home Assistant",
            "appType": "API_ONLY",
            "classifications": ["CONNECTED_SERVICE"],
            "apiOnly": {},
            "oauth": {"clientName": "Home Assistant", "scope": SCOPES, "redirectUris": [redirect_uri]},
        }
        session = async_get_clientsession(self.hass)
        headers = {"Authorization": "Bearer " + pat, "Accept": "application/json"}
        try:
            # /smartapps is what Home Assistant's own integration uses; /v1/apps is the older endpoint
            # the SmartThings CLI (`apps:create`) uses, which some accounts are still allowed on
            for path in APP_PATHS:
                async with session.post(API + path, json=body, timeout=30, headers=headers) as resp:
                    status = resp.status
                    data = await resp.json(content_type=None) if status < 400 else None
                    if status >= 400:  # SmartThings' error (code + message, no secrets)
                        _LOGGER.debug("SmartThings refused to create the app at %s: HTTP %s %s",
                                      path, status, (await resp.text())[:400])
                if status not in (403, 404):
                    self._app_path = path
                    break
            token_reads = None
            if status == 403:  # the token's scopes, or the account? see if the token can read devices
                async with session.get(API + "/v1/devices", timeout=30, headers=headers) as resp:
                    token_reads = resp.status == 200
                    _LOGGER.debug("The same token reading devices: HTTP %s", resp.status)
        except Exception as err:  # network errors: never log the token
            _LOGGER.warning("Could not reach SmartThings to create the app: %s", type(err).__name__)
            raise _PatError("cannot_connect") from None
        if status == 401:
            raise _PatError("invalid_pat")
        if status == 403:
            # the token works but may not create apps: no Apps scopes, or no API plan on the account
            raise _PatError("app_forbidden" if token_reads else "scopes_missing")
        if status == 429:
            raise _PatError("quota_exceeded")
        if status >= 400 or not isinstance(data, dict) or "oauthClientId" not in data:
            _LOGGER.warning("SmartThings did not create the app: HTTP %s", status)
            raise _PatError("cannot_connect")
        return data["oauthClientId"], data["oauthClientSecret"]

    async def async_oauth_create_entry(self, data: dict) -> config_entries.ConfigFlowResult:
        """The login came back: keep the app's credentials and the refresh token."""
        token = data.get("token") or {}
        if not token.get("refresh_token"):
            return self.async_abort(reason="no_refresh_token")
        await self.async_set_unique_id(self.flow_impl.client_id)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=TITLE, data={
            CONF_OAUTH_CLIENT_ID: self.flow_impl.client_id,
            CONF_OAUTH_CLIENT_SECRET: self.flow_impl.client_secret,
            CONF_SEED_REFRESH_TOKEN: token["refresh_token"],
        })

    # --- 3. manual -----------------------------------------------------------------------------

    async def async_step_manual(self, user_input=None):
        if user_input is not None:
            user_input = {k: v.strip() for k, v in user_input.items()}
            await self.async_set_unique_id(user_input[CONF_OAUTH_CLIENT_ID])
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=TITLE, data=user_input)
        return self.async_show_form(step_id="manual", data_schema=MANUAL_SCHEMA)


class ExcludeOptionsFlow(config_entries.OptionsFlow):
    """Pick the devices this integration should leave alone."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            return self.async_create_entry(data={
                CONF_EXCLUDE_DEVICES: list(user_input.get(CONF_EXCLUDE_DEVICES) or []),
                CONF_EXCLUDE_NAMES: (user_input.get(CONF_EXCLUDE_NAMES) or "").strip(),
                CONF_DETAILED_LOGS: bool(user_input.get(CONF_DETAILED_LOGS)),
                CONF_EVENT_STREAM: bool(user_input.get(CONF_EVENT_STREAM)),
            })

        from .macs import device_mac

        current = self.config_entry.options
        excluded = list(current.get(CONF_EXCLUDE_DEVICES) or [])
        coord = self.hass.data.get(DOMAIN, {}).get("appliances")
        listed = dict(getattr(coord, "listed", {}) or {})
        statuses = getattr(coord, "data", None) or {}
        choices = []
        for dev_id, label in sorted(listed.items(), key=lambda kv: kv[1].lower()):
            mac = device_mac(self.hass, dev_id, label, statuses.get(dev_id))
            choices.append(SelectOptionDict(value=dev_id, label=f"{label} · {mac or 'MAC ?'}"))
        for dev_id in excluded:  # excluded earlier, gone from SmartThings since: keep it removable
            if dev_id not in listed:
                choices.append(SelectOptionDict(value=dev_id, label=f"{dev_id} · not in SmartThings now"))

        schema = vol.Schema({
            vol.Optional(CONF_EXCLUDE_DEVICES, default=excluded): SelectSelector(
                SelectSelectorConfig(options=choices, multiple=True, mode=SelectSelectorMode.LIST)),
            vol.Optional(CONF_EXCLUDE_NAMES,
                         description={"suggested_value": current.get(CONF_EXCLUDE_NAMES, "")}): str,
            vol.Optional(CONF_DETAILED_LOGS, default=bool(current.get(CONF_DETAILED_LOGS))): bool,
            vol.Optional(CONF_EVENT_STREAM, default=bool(current.get(CONF_EVENT_STREAM))): bool,
        })
        return self.async_show_form(step_id="init", data_schema=schema)
