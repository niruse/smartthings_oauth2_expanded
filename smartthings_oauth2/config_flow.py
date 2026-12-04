"""Config flow for SmartThings OAuth2.

The client secret and refresh token are typed into password fields and kept only in the config entry
(Home Assistant's own private storage). Nothing is written to a file in /config, and the form never
shows a stored secret back.
"""
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .const import CONF_OAUTH_CLIENT_ID, CONF_OAUTH_CLIENT_SECRET, CONF_SEED_REFRESH_TOKEN, DOMAIN

SECRET = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))

DATA_SCHEMA = vol.Schema({
    vol.Required(CONF_OAUTH_CLIENT_ID): str,
    vol.Required(CONF_OAUTH_CLIENT_SECRET): SECRET,
    vol.Required(CONF_SEED_REFRESH_TOKEN): SECRET,
})


class SmartThingsOAuth2ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for SmartThings OAuth2."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            user_input = {k: v.strip() for k, v in user_input.items()}
            await self.async_set_unique_id(user_input[CONF_OAUTH_CLIENT_ID])
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title="SmartThings OAuth2", data=user_input)
        return self.async_show_form(step_id="user", data_schema=DATA_SCHEMA)
