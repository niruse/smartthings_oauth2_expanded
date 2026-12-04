"""Where the SmartThings tokens are kept.

SmartThings hands out a new refresh token on every refresh and the old one stops working, so losing
the latest one means setting the integration up again. The tokens are kept in Home Assistant's own
storage (.storage/smartthings_oauth2.<entry id>): written atomically, readable only by Home Assistant
(0600), and never shown in the UI, in attributes or in the logs.

Older versions kept everything, client secret included, in /config/smartthings_token.json. That file
is read once, moved here, and deleted.
"""
import json
import logging
import os

from homeassistant.helpers.storage import Store

from .const import CONF_SEED_REFRESH_TOKEN, DOMAIN

_LOGGER = logging.getLogger(__name__)

LEGACY_TOKEN_FILE = "smartthings_token.json"  # in the config folder
STORAGE_VERSION = 1


class TokenStore:
    """The latest refresh token and access token, in memory and in .storage."""

    def __init__(self, hass, entry):
        self._hass = hass
        self._entry = entry
        self._store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}", private=True, atomic_writes=True)
        self.refresh_token = None
        self.access_token = None
        self.expires_at = None  # ISO time, or None

    async def async_load(self):
        data = await self._store.async_load() or {}
        if not data.get("refresh_token"):
            legacy = await self._hass.async_add_executor_job(self._read_legacy_file)
            if legacy.get("refresh_token"):
                data = {"refresh_token": legacy["refresh_token"], "access_token": legacy.get("access_token")}
                await self._store.async_save(data)
                await self._hass.async_add_executor_job(self._remove_legacy_file)
                _LOGGER.info("Moved the SmartThings tokens from %s into Home Assistant storage", LEGACY_TOKEN_FILE)
        self.refresh_token = data.get("refresh_token") or self._entry.data.get(CONF_SEED_REFRESH_TOKEN)
        self.access_token = data.get("access_token")
        self.expires_at = data.get("expires_at")

    async def async_update(self, refresh_token, access_token, expires_at):
        """Keep a fresh pair. Saved before anything else: the old refresh token no longer works."""
        self.refresh_token, self.access_token, self.expires_at = refresh_token, access_token, expires_at
        await self._store.async_save(
            {"refresh_token": refresh_token, "access_token": access_token, "expires_at": expires_at}
        )
        # The seed from the setup form is spent now: don't keep it next to the client secret.
        if CONF_SEED_REFRESH_TOKEN in self._entry.data:
            data = {k: v for k, v in self._entry.data.items() if k != CONF_SEED_REFRESH_TOKEN}
            self._hass.config_entries.async_update_entry(self._entry, data=data)

    async def async_remove(self):
        await self._store.async_remove()

    def _legacy_path(self):
        return self._hass.config.path(LEGACY_TOKEN_FILE)

    def _read_legacy_file(self):
        path = self._legacy_path()
        if not os.path.exists(path):
            return {}
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            _LOGGER.warning("Could not read %s, ignoring it", LEGACY_TOKEN_FILE)
            return {}

    def _remove_legacy_file(self):
        try:
            os.remove(self._legacy_path())
        except OSError:
            _LOGGER.warning("Could not delete %s: delete it by hand, it holds the client secret", LEGACY_TOKEN_FILE)
