"""Doors, child lock, remote control, wrinkle prevent (see standalone.py)."""
from __future__ import annotations

from .const import DOMAIN
from .standalone import standalone_entities


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_entities(standalone_entities(hass.data[DOMAIN]["appliances"], "binary_sensor"))
