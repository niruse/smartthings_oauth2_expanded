"""SmartThings OAuth2 Integration for Home Assistant.

Keeps the SmartThings token alive (sensor.py) and uses it to send commands to the Samsung
washer / dryer / fridge (appliance.py, select.py, switch.py, appliance_entities.py, send_command)."""
import logging

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.helpers import config_validation as cv

from .appliance import SmartThingsAppliances
from .const import CONF_DETAILED_LOGS, DOMAIN
from .logs import IntegrationLog
from .storage import TokenStore

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR, Platform.SELECT, Platform.SWITCH, Platform.NUMBER]

SEND_SCHEMA = vol.Schema({
    vol.Required("device"): cv.string,                 # washer / dryer / label / deviceId
    vol.Required("capability"): cv.string,
    vol.Required("command"): cv.string,
    vol.Optional("arguments", default=[]): list,
    vol.Optional("component", default="main"): cv.string,
    vol.Optional("check_remote", default=True): cv.boolean,
})


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up SmartThings OAuth2 from a config entry."""
    hass.data.setdefault(DOMAIN, {})
    # bounded, in-memory log (logs.py): Download diagnostics shows it, the disk never fills
    log = IntegrationLog()
    log.start(detailed=bool(entry.options.get(CONF_DETAILED_LOGS)))
    hass.data[DOMAIN]["log"] = log
    entry.async_on_unload(log.stop)

    tokens = TokenStore(hass, entry)
    await tokens.async_load()
    hass.data[DOMAIN][entry.entry_id] = tokens

    coord = SmartThingsAppliances(hass, tokens, entry)
    # Not async_config_entry_first_refresh: a SmartThings hiccup must not take the token keeper
    # (the sensor) down with it -- the selects just start unavailable and recover on the next poll.
    await coord.async_refresh()
    hass.data[DOMAIN]["appliances"] = coord

    async def _send(call: ServiceCall) -> ServiceResponse:
        d = call.data
        result = await coord.async_command(d["device"], d["capability"], d["command"], d["arguments"],
                                           d["component"], d["check_remote"])
        return {"result": result}

    hass.services.async_register(DOMAIN, "send_command", _send, schema=SEND_SCHEMA,
                                 supports_response=SupportsResponse.OPTIONAL)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # a changed exclude list (Configure) takes effect by reloading
    entry.async_on_unload(entry.add_update_listener(_async_options_changed))
    return True


async def _async_options_changed(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.services.async_remove(DOMAIN, "send_command")
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        hass.data[DOMAIN].pop("appliances", None)
        hass.data[DOMAIN].pop("log", None)
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Removing the integration also removes its stored tokens."""
    await TokenStore(hass, entry).async_remove()
