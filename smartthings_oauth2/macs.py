"""A SmartThings device's network MAC address, for telling devices apart in the exclude list.

1. What SmartThings itself reports: the official integration's device connections, or the
   samsungim.deviceStatus wifiMac. Many Samsung appliances report neither.
2. Otherwise a network tracker (UniFi, a router integration...) whose name or host name matches the
   device's name -- "Washer" finds "Samsung-Washer", "Fridge" also finds "Refrigerator". Only an
   unambiguous match counts.
"""
from __future__ import annotations

import re

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .official import OFFICIAL

SYNONYMS = {
    "fridge": {"refrigerator", "ref"}, "refrigerator": {"fridge"},
    "washer": {"washing"}, "washing": {"washer"},
    "dryer": {"dryer"}, "tv": {"television"}, "television": {"tv"},
    "ac": {"air conditioner", "aircon"}, "vacuum": {"robot"},
}
STOP = {"samsung", "the", "my", "smart", "room", "commands"}


def _words(label: str) -> set[str]:
    words = {w for w in re.split(r"[^a-z0-9א-ת]+", label.lower()) if len(w) >= 2 and w not in STOP}
    for w in list(words):
        words |= SYNONYMS.get(w, set())
    return words


def device_mac(hass: HomeAssistant, device_id: str, label: str, status: dict | None = None) -> str | None:
    device = dr.async_get(hass).async_get_device(identifiers={(OFFICIAL, device_id)})
    if device is not None:
        for kind, value in device.connections:
            if kind == dr.CONNECTION_NETWORK_MAC:
                return value.lower()
    info = (((status or {}).get("main") or {}).get("samsungim.deviceStatus") or {}).get("status") or {}
    if isinstance(info.get("value"), dict) and info["value"].get("wifiMac"):
        return str(info["value"]["wifiMac"]).lower()

    words = _words(label)
    if not words:
        return None
    found = set()
    for state in hass.states.async_all("device_tracker"):
        mac = state.attributes.get("mac")
        if not mac:
            continue
        text = f"{state.name} {state.attributes.get('host_name') or ''}".lower()
        text_words = set(re.split(r"[^a-z0-9א-ת]+", text))
        if any((w in text_words) or (" " in w and w in text) for w in words):
            found.add(str(mac).lower())
    return found.pop() if len(found) == 1 else None
