"""Sensor for SmartThings OAuth2 Integration.

Every 6 hours it trades the refresh token for a new access token and a new refresh token.

The state is the current access token, so REST sensors can use it in a header (see Samples/). Nothing
else secret is exposed: the refresh token lives only in Home Assistant's private storage (storage.py),
and the attributes say only whether the last refresh worked and when the token expires.
"""
import logging
from datetime import timedelta

from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from .api.smartthings_ver2 import TokenRefreshError, refresh_smartthings_token
from .const import CONF_OAUTH_CLIENT_ID, CONF_OAUTH_CLIENT_SECRET, DOMAIN

_LOGGER = logging.getLogger(__name__)

# Access tokens live 24 hours; refreshing every 6 leaves room for a failed try or two.
REFRESH_EVERY = timedelta(hours=6)
STATUS = "סטאטוס הרשמה"


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up the SmartThings sensor from a config entry."""
    async_add_entities([SmartThingsSensor(entry, hass.data[DOMAIN][entry.entry_id])])


class SmartThingsSensor(SensorEntity):
    """Holds the current SmartThings access token and keeps it fresh."""

    _attr_name = "SmartThings Sensor"
    _attr_icon = "mdi:key-chain-variant"
    # It refreshes on its own timer (below), not on Home Assistant's 30-second poll.
    _attr_should_poll = False
    # history keeps none of the attributes
    _unrecorded_attributes = frozenset({STATUS, "expires_at", "last_error"})

    def __init__(self, entry, tokens):
        self._attr_unique_id = f"{entry.entry_id}_token"
        self._client_id = entry.data[CONF_OAUTH_CLIENT_ID]
        self._client_secret = entry.data[CONF_OAUTH_CLIENT_SECRET]
        self._tokens = tokens
        self._attr_native_value = tokens.access_token
        self._attr_extra_state_attributes = {STATUS: "Not Registered"}

    async def async_added_to_hass(self):
        """Refresh once now, then every REFRESH_EVERY."""
        await self._async_refresh()
        self.async_on_remove(async_track_time_interval(self.hass, self._async_refresh, REFRESH_EVERY))

    async def _async_refresh(self, _now=None):
        await self.async_refresh_token()
        self.async_write_ha_state()

    async def async_refresh_token(self):
        """Swap the refresh token for a new access token."""
        if not self._tokens.refresh_token:
            self._attr_extra_state_attributes = {STATUS: "Error", "last_error": "no refresh token: set the integration up again"}
            return
        try:
            data = await self.hass.async_add_executor_job(
                refresh_smartthings_token, self._client_id, self._client_secret, self._tokens.refresh_token
            )
        except TokenRefreshError as err:
            _LOGGER.warning("SmartThings token refresh failed: %s", err)
            # keep the last access token: it may still be valid for a while
            self._attr_extra_state_attributes = {**self._attr_extra_state_attributes, STATUS: "Error", "last_error": str(err)}
            return

        expires_at = None
        if isinstance(data.get("expires_in"), (int, float)):
            expires_at = (dt_util.utcnow() + timedelta(seconds=data["expires_in"])).isoformat()
        await self._tokens.async_update(data["refresh_token"], data["access_token"], expires_at)
        self._attr_native_value = data["access_token"]
        self._attr_extra_state_attributes = {STATUS: "Registered", "expires_at": expires_at}
