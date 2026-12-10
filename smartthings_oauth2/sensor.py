"""Sensor for SmartThings OAuth2 Integration.

The state is a valid SmartThings access token, because rests.yaml puts it in a REST header.

Where the token comes from:
  * Home Assistant's own SmartThings integration, when it is set up (official.py). It keeps its token
    valid itself; this re-reads it every 30 minutes, which costs no API call until it is near expiry.
  * Otherwise this integration's own OAuth login: every 6 hours it trades the refresh token for a new
    pair, kept in Home Assistant's private storage (storage.py). That keeps running in the background
    while the official token is used, so it is ready if the official integration goes away.

Nothing else secret is exposed: the attributes say only where the token comes from, whether the last
refresh worked and when it expires, and history keeps none of them.

It refreshes on its own timer, not on Home Assistant's poll: with polling on, a config-entry platform
polls every 30 seconds.
"""
import logging
from datetime import timedelta

from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from .const import CONF_OAUTH_CLIENT_ID, CONF_OAUTH_CLIENT_SECRET, DOMAIN
from .official import official_token
from .storage import NO_LOGIN

_LOGGER = logging.getLogger(__name__)

CHECK_EVERY = timedelta(minutes=30)
# Our own access tokens live 24 hours; refreshing every 6 leaves room for a failed try or two.
OWN_REFRESH_EVERY = timedelta(hours=6)
STATUS = "סטאטוס הרשמה"


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up the SmartThings sensor from a config entry."""
    async_add_entities([SmartThingsSensor(entry, hass.data[DOMAIN][entry.entry_id])])

    # Washer / dryer / fridge read-outs.
    from .appliance_entities import appliance_sensors

    coord = hass.data[DOMAIN].get("appliances")
    if coord is not None:
        async_add_entities(appliance_sensors(coord))
        from .standalone import standalone_entities

        async_add_entities(standalone_entities(coord, "sensor"))


class SmartThingsSensor(SensorEntity):
    """Holds a valid SmartThings access token."""

    _attr_name = "SmartThings Sensor"
    _attr_icon = "mdi:key-chain-variant"
    _attr_should_poll = False
    # history keeps none of the attributes
    _unrecorded_attributes = frozenset({STATUS, "source", "expires_at", "last_error"})

    def __init__(self, entry, tokens):
        self._client_id = entry.data.get(CONF_OAUTH_CLIENT_ID)
        self._client_secret = entry.data.get(CONF_OAUTH_CLIENT_SECRET)
        self._tokens = tokens
        self._own_refreshed = None
        self._own_error = None
        self._attr_native_value = tokens.access_token
        self._attr_extra_state_attributes = {STATUS: "Not Registered"}

    async def async_added_to_hass(self):
        await self._async_check()
        self.async_on_remove(async_track_time_interval(self.hass, self._async_check, CHECK_EVERY))

    async def _async_check(self, _now=None):
        if (self._own_refreshed is None or dt_util.utcnow() - self._own_refreshed >= OWN_REFRESH_EVERY
                or self._tokens.expires_within(timedelta(hours=2))):
            await self._async_refresh_own()
        token = await official_token(self.hass)
        if token:
            self._attr_native_value = token
            self._attr_extra_state_attributes = {STATUS: "Registered", "source": "smartthings integration"}
        elif self._own_error:
            self._attr_native_value = self._tokens.access_token  # may still be valid for a while
            self._attr_extra_state_attributes = {STATUS: "Error", "source": "own login", "last_error": self._own_error}
        else:
            self._attr_native_value = self._tokens.access_token
            self._attr_extra_state_attributes = {STATUS: "Registered", "source": "own login",
                                                 "expires_at": self._tokens.expires_at}
        self.async_write_ha_state()

    async def _async_refresh_own(self):
        """Swap our own refresh token for a new access token (storage.py does it, one at a time)."""
        ok = await self._tokens.async_refresh()
        self._own_error = self._tokens.last_error
        if ok or self._own_error == NO_LOGIN:
            self._own_refreshed = dt_util.utcnow()
        else:  # not stamped: tried again at the next 30-minute check, not 6 hours later
            log = _LOGGER.debug if await official_token(self.hass) else _LOGGER.warning
            log("SmartThings own token refresh failed: %s", self._own_error)
