"""Dryer auto cycle link (see appliance_entities.py)."""
from __future__ import annotations

from .appliance_entities import AutoCycleLink
from .const import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    coord = hass.data[DOMAIN]["appliances"]
    if "dryer" in coord.devices:
        async_add_entities([AutoCycleLink(coord, "dryer")])
    from .standalone import standalone_entities

    async_add_entities(standalone_entities(coord, "switch"))
