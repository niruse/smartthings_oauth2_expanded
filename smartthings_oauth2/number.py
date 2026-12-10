"""Numeric settings found on any SmartThings device (see options.py)."""
from __future__ import annotations

from .const import DOMAIN
from .option_entities import option_entities


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    from .standalone import standalone_entities

    coord = hass.data[DOMAIN]["appliances"]
    async_add_entities(option_entities(hass, coord, "number") + standalone_entities(coord, "number"))
