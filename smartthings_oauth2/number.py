"""Numeric settings found on any SmartThings device (see options.py)."""
from __future__ import annotations

from .const import DOMAIN
from .option_entities import option_entities


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_entities(option_entities(hass, hass.data[DOMAIN]["appliances"], "number"))
