"""Config flow for SmartThings OAuth2.

The client secret and refresh token are typed into password fields and kept only in the config entry
(Home Assistant's own private storage). Nothing is written to a file in /config, and the form never
shows a stored secret back.

Configure (options): the exclude list -- devices picked by name (with their MAC, to tell look-alikes
apart), plus words that leave out any device whose name has one, now or added later.
"""
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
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
    CONF_EXCLUDE_DEVICES,
    CONF_EXCLUDE_NAMES,
    CONF_OAUTH_CLIENT_ID,
    CONF_OAUTH_CLIENT_SECRET,
    CONF_SEED_REFRESH_TOKEN,
    DOMAIN,
)

SECRET = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))

DATA_SCHEMA = vol.Schema({
    vol.Required(CONF_OAUTH_CLIENT_ID): str,
    vol.Required(CONF_OAUTH_CLIENT_SECRET): SECRET,
    vol.Required(CONF_SEED_REFRESH_TOKEN): SECRET,
})


class SmartThingsOAuth2ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for SmartThings OAuth2."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return ExcludeOptionsFlow()

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            user_input = {k: v.strip() for k, v in user_input.items()}
            await self.async_set_unique_id(user_input[CONF_OAUTH_CLIENT_ID])
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title="SmartThings OAuth2", data=user_input)
        return self.async_show_form(step_id="user", data_schema=DATA_SCHEMA)


class ExcludeOptionsFlow(config_entries.OptionsFlow):
    """Pick the devices this integration should leave alone."""

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(data={
                CONF_EXCLUDE_DEVICES: list(user_input.get(CONF_EXCLUDE_DEVICES) or []),
                CONF_EXCLUDE_NAMES: (user_input.get(CONF_EXCLUDE_NAMES) or "").strip(),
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
        })
        return self.async_show_form(step_id="init", data_schema=schema)
