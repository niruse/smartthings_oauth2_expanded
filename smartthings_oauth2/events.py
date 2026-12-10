"""Live device status over SmartThings' event stream (Server-Sent Events), with this integration's own login.

The same thing Home Assistant's SmartThings integration does (pysmartthings `subscribe`):
  POST /v1/sse/subscriptions  -> {"subscriptionId", "registrationUrl"}
  GET  registrationUrl        (Accept: text/event-stream) -> "event: DEVICE_EVENT / data: {...}" lines

OFF unless "Live updates" is ticked in Configure, because it needs two things most accounts lack
(checked 2026-12-10): a SmartThings API plan that includes SSE (a paid plan; without it every call is
refused with HTTP 403, which is what took the official integration down on Home Assistant 2026.12) and
the `sse` scope on this integration's login (SCOPES in config_flow.py does not ask for it: add it and
log in again once a plan exists). Whenever the stream is not open the coordinator reads over REST as
before. Nothing here logs a token. Written from the sources, never run against a real stream.
"""
from __future__ import annotations

import asyncio
import json
import logging
import random
import time
from typing import TYPE_CHECKING

import aiohttp
from yarl import URL

from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .official import official_status

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

    from .appliance import SmartThingsAppliances

_LOGGER = logging.getLogger(__name__)
SUBSCRIPTIONS = "https://api.smartthings.com/v1/sse/subscriptions"
EVENT_TYPES = ["DEVICE_EVENT", "DEVICE_LIFECYCLE_EVENT", "DEVICE_HEALTH_EVENT"]
READ_TIMEOUT = 120        # no line (not even a keepalive) for this long: the connection is dead
BACKOFF_MAX = 300
IDLE = 60                 # nothing to do right now (official integration live / no token): look again
NO_ACCESS = 6 * 3600      # 402 / 403: no plan or no `sse` scope -- polling carries on meanwhile


class _Refused(Exception):
    def __init__(self, status: int, text: str, reset: str | None = None) -> None:
        super().__init__(f"HTTP {status} {text[:200]}")
        self.status, self.reset = status, reset


class EventStream:
    def __init__(self, hass: HomeAssistant, coord: SmartThingsAppliances) -> None:
        self.hass, self.coord = hass, coord
        self._store = Store(hass, 1, f"{DOMAIN}.event_subscription")
        self._task: asyncio.Task | None = None
        self._stopping = False
        self.state = "off"    # for diagnostics: off / idle / open / waiting N s / blocked / failed

    def async_start(self, entry: ConfigEntry) -> None:
        self._task = self.hass.async_create_background_task(self._guarded(), f"{DOMAIN}_events")
        entry.async_on_unload(self.async_stop)

        async def _stop(_event) -> None:
            await self.async_stop()
        entry.async_on_unload(self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _stop))

    async def async_stop(self) -> None:
        self._stopping = True
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _guarded(self) -> None:
        """A mistake in here must never reach the rest of the integration: polling carries on."""
        try:
            await self._run()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            self.state = "failed"
            _LOGGER.exception("The SmartThings event stream stopped on an error; staying on polling")
            try:
                self.coord.async_stream_state(False)
            except Exception:  # noqa: BLE001
                pass

    # --- the loop ----------------------------------------------------------------------------

    async def _run(self) -> None:
        left = (await self._store.async_load() or {}).get("id")   # from before a crash / power cut
        tries = 0
        while True:
            token = self.coord.tokens.access_token if self.coord.tokens else None
            wait: float | None = None
            began = time.monotonic()
            self.state = "connecting"
            try:
                if not token or not self.coord.all_devices or official_status(self.hass):
                    self.state, wait = "idle", IDLE
                else:
                    if left:
                        await self._delete(left, token)
                        left = None
                    await self._listen(token)     # returns when the stream ends: goodbye, closed, silent
            except _Refused as err:
                if err.status == 418:             # flagged as a problem client: retrying makes it worse
                    _LOGGER.error("SmartThings blocked the event stream (HTTP 418): staying on polling")
                    self.state = "blocked"
                    return
                if err.status in (402, 403):
                    _LOGGER.warning("No SmartThings event stream (%s): the login lacks the `sse` scope or "
                                    "the account's plan has no SSE. Polling instead; next try in 6 h", err)
                    wait = NO_ACCESS
                elif err.status == 429:
                    reset = float(err.reset) if (err.reset or "").replace(".", "", 1).isdigit() else 60
                    wait = max(60, reset / 1000 if reset > 1000 else reset)   # docs disagree: s or ms
                elif err.status in (401, 409, 422):   # token being refreshed / subscription limit
                    wait = BACKOFF_MAX
                _LOGGER.debug("Event stream refused: %s", err)
            except (aiohttp.ClientError, TimeoutError, ValueError, KeyError) as err:
                _LOGGER.debug("Event stream error: %s %s", type(err).__name__, err)
            if time.monotonic() - began > 60:
                tries = 0
            if wait is None:
                wait = min(2 ** tries, BACKOFF_MAX) * (1 + random.uniform(0.10, 0.25))
                tries += 1
            if self.state != "idle":
                self.state = f"waiting {int(wait)} s"
            await asyncio.sleep(wait)

    async def _listen(self, token: str) -> None:
        locations = sorted(self.coord.locations)[:10] or ["ALL"]
        sub = await self._call("POST", SUBSCRIPTIONS, token, {
            "name": "Home Assistant smartthings_oauth2",
            "subscriptionFilters": [{"type": "LOCATIONIDS", "value": locations, "eventType": EVENT_TYPES}],
        })
        sub_id, url = sub["subscriptionId"], URL(sub["registrationUrl"])
        await self._store.async_save({"id": sub_id})
        try:
            # the token goes only to SmartThings
            if url.scheme != "https" or not (url.host or "").endswith(".smartthings.com"):
                raise ValueError("unexpected registrationUrl host")
            session = async_get_clientsession(self.hass)
            # no total timeout: the request lives for hours; the per-line timeout below finds a dead one
            timeout = aiohttp.ClientTimeout(total=None, connect=None, sock_connect=5, sock_read=None)
            headers = {"Authorization": "Bearer " + token, "Accept": "text/event-stream"}
            async with session.get(url, headers=headers, timeout=timeout) as resp:
                if resp.status >= 400:
                    raise _Refused(resp.status, await resp.text(), resp.headers.get("X-RateLimit-Reset"))
                self.state = "open"
                self.coord.async_stream_state(True)
                await self._read(resp)
        finally:
            if not self._stopping:
                self.coord.async_stream_state(False)
            await self._delete(sub_id, token)

    async def _read(self, resp: aiohttp.ClientResponse) -> None:
        event, data = "", []
        while True:
            try:
                raw = await asyncio.wait_for(resp.content.readline(), READ_TIMEOUT)
            except TimeoutError:
                _LOGGER.info("SmartThings event stream silent for %s s: reconnecting", READ_TIMEOUT)
                return
            if not raw:                                   # closed by SmartThings (subscription expired)
                return
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            if line == "":
                if data and not self._dispatch(event or "message", "\n".join(data)):
                    return
                event, data = "", []
            elif not line.startswith(":"):                # ":" = comment / keepalive
                name, sep, value = line.partition(":")
                if sep and value.startswith(" "):
                    value = value[1:]
                if name == "event":
                    event = value
                elif name == "data":
                    data.append(value)

    def _dispatch(self, event: str, data: str) -> bool:
        """False ends the connection."""
        if event == "CONTROL_EVENT":                      # "welcome" (also the keepalive) / "goodbye"
            return data not in ("goodbye", "goobye")
        try:
            msg = json.loads(data)
        except ValueError:
            return True
        if not isinstance(msg, dict):
            return True
        if event == "DEVICE_EVENT":
            self.coord.async_apply_event(msg.get("deviceEvent") or {})
        elif event in ("DEVICE_HEALTH_EVENT", "DEVICE_LIFECYCLE_EVENT"):
            self.coord.async_stream_hint(lifecycle=event == "DEVICE_LIFECYCLE_EVENT")
        return True

    # --- REST --------------------------------------------------------------------------------

    async def _call(self, method: str, url: str, token: str, body: dict | None = None) -> dict:
        session = async_get_clientsession(self.hass)
        headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
        async with session.request(method, url, json=body, headers=headers,
                                   timeout=aiohttp.ClientTimeout(total=20)) as resp:
            text = await resp.text()
            if resp.status >= 400:
                raise _Refused(resp.status, text, resp.headers.get("X-RateLimit-Reset"))
            return json.loads(text) if text else {}

    async def _delete(self, sub_id: str, token: str) -> None:
        """Best effort: an expired or already deleted subscription answers 403 / 404."""
        try:
            await self._call("DELETE", f"{SUBSCRIPTIONS}/{sub_id}", token)
        except (_Refused, aiohttp.ClientError, TimeoutError, ValueError):
            pass
        await self._store.async_save({})
