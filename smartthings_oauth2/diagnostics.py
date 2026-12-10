"""Download diagnostics: the in-memory log (logs.py) and a summary. No tokens or secrets."""
from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_DETAILED_LOGS, CONF_EXCLUDE_DEVICES, CONF_EXCLUDE_NAMES, DOMAIN


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    data = hass.data.get(DOMAIN, {})
    coord = data.get("appliances")
    log = data.get("log")
    sensor = hass.states.get("sensor.smartthings_sensor")
    return {
        "setup": "own login" if entry.data.get("oauth_client_id") else "SmartThings integration only",
        "token_source": sensor.attributes.get("source") if sensor else None,
        "token_status": {k: v for k, v in (sensor.attributes if sensor else {}).items()
                         if k in ("last_error", "expires_at")},
        "live_status": getattr(coord, "live", None),
        "event_stream": getattr(data.get("events"), "state", "off"),
        "offline": sorted(getattr(coord, "offline", []) or []),
        "api_calls_this_month": (getattr(coord, "_calls", None) or [None, None])[1],
        "devices": {dev_id: dev["label"] for dev_id, dev in (getattr(coord, "all_devices", {}) or {}).items()},
        "excluded": {"devices": entry.options.get(CONF_EXCLUDE_DEVICES, []),
                     "names": entry.options.get(CONF_EXCLUDE_NAMES, "")},
        "detailed_logs": bool(entry.options.get(CONF_DETAILED_LOGS)),
        "last_update_ok": getattr(coord, "last_update_success", None),
        "log": log.lines() if log else [],
    }
