"""Borrowing from Home Assistant's own SmartThings integration, when it is set up.

That integration already holds a SmartThings login (it keeps its token valid itself) and gets every
device's status pushed live over SmartThings' event stream. Using both means this integration needs no
login of its own and makes no status calls at all: under SmartThings' API plans (from December 2026,
100,000 calls a month on the Developer Plan) every saved call counts.

Everything here is read-only and defensive: if the official integration is missing, not loaded, or its
internals change, the callers fall back to this integration's own token and REST polling.
"""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)
OFFICIAL = "smartthings"


def official_data(hass: HomeAssistant) -> Any | None:
    """The official integration's runtime data (devices + client), or None."""
    for entry in hass.config_entries.async_entries(OFFICIAL):
        if entry.state is ConfigEntryState.LOADED:
            data = getattr(entry, "runtime_data", None)
            if data is not None and hasattr(data, "devices") and hasattr(data, "client"):
                return data
    return None


async def official_token(hass: HomeAssistant) -> str | None:
    """A valid access token from the official integration (it refreshes it when needed), or None."""
    data = official_data(hass)
    refresh = getattr(getattr(data, "client", None), "refresh_token_function", None)
    if refresh is None:
        return None
    try:
        token = await refresh()
    except Exception as err:  # noqa: BLE001 - any failure means: use our own token instead
        _LOGGER.debug("Official SmartThings token not available: %s", type(err).__name__)
        return None
    return token if isinstance(token, str) and token else None


def official_status(hass: HomeAssistant) -> dict[str, dict] | None:
    """Live status of every device, in the REST API's shape:
    {device_id: {component: {capability: {attribute: {"value": ..., "unit": ...}}}}}."""
    data = official_data(hass)
    if data is None:
        return None
    out: dict[str, dict] = {}
    try:
        for device_id, full in data.devices.items():
            comps: dict[str, dict] = {}
            for comp, caps in (getattr(full, "status", None) or {}).items():
                comps[str(comp)] = {
                    str(cap): {
                        str(attr): {"value": getattr(st, "value", None), "unit": getattr(st, "unit", None)}
                        for attr, st in attrs.items()
                    }
                    for cap, attrs in caps.items()
                }
            out[str(device_id)] = comps
    except (AttributeError, TypeError) as err:
        _LOGGER.debug("Could not read the official SmartThings status: %s", err)
        return None
    return out


def official_has_control(hass: HomeAssistant, device_id: str, component: str, capability: str) -> bool:
    """Does the official integration already offer a control for this capability on this device?"""
    from homeassistant.helpers import entity_registry as er

    # an entry that failed to set up (or is disabled) offers nothing: its entities are only leftovers
    dead = (ConfigEntryState.SETUP_ERROR, ConfigEntryState.FAILED_UNLOAD)
    alive = {e.entry_id for e in hass.config_entries.async_entries(OFFICIAL)
             if e.disabled_by is None and e.state not in dead}
    if not alive:
        return False
    controls = {"select", "number", "switch", "button", "climate", "fan", "light", "cover", "valve",
                "water_heater", "media_player", "lock", "vacuum", "humidifier", "time", "text"}
    base = f"{device_id}_{component}_{capability}"
    for ent in er.async_get(hass).entities.values():
        if (ent.platform == OFFICIAL and ent.domain in controls and ent.config_entry_id in alive
                and (ent.unique_id == base or ent.unique_id.startswith(base + "_"))):
            return True
    return False
