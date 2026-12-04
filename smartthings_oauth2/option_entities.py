"""Select and number entities for the settings options.py finds. They sit on the official SmartThings
integration's device when it has one, so each device's controls stay together."""
from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.components.select import SelectEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .appliance import SmartThingsAppliances
from .const import DOMAIN
from .official import OFFICIAL, official_data
from .options import OptionSpec, cast, discover, humanize


class _Option(CoordinatorEntity[SmartThingsAppliances]):
    _attr_has_entity_name = True

    def __init__(self, coord: SmartThingsAppliances, spec: OptionSpec) -> None:
        super().__init__(coord)
        self.spec = spec
        self._attr_unique_id = spec.unique_id
        self._attr_name = humanize(spec)
        self._attr_icon = "mdi:tune-variant"
        label = coord.all_devices.get(spec.device_id, {}).get("label", spec.device_id)
        official = official_data(coord.hass)
        domain = OFFICIAL if official is not None and spec.device_id in official.devices else DOMAIN
        self._attr_device_info = {"identifiers": {(domain, spec.device_id)}, "name": label}

    def _status(self) -> dict:
        s = self.spec
        return (self.coordinator.data or {}).get(s.device_id, {}).get(s.component, {}).get(s.capability, {})

    def _value(self):
        return (self._status().get(self.spec.attribute) or {}).get("value")

    @property
    def available(self) -> bool:
        return super().available and self.spec.attribute in self._status()

    @property
    def extra_state_attributes(self):
        s = self.spec
        return {"capability": s.capability, "attribute": s.attribute, "component": s.component, "command": s.command}

    async def _send(self, value) -> None:
        s = self.spec
        await self.coordinator.async_command(s.device_id, s.capability, s.command, [cast(s, value)],
                                             s.component, check_remote=False)


class OptionSelect(_Option, SelectEntity):
    @property
    def options(self) -> list[str]:
        if self.spec.supported_attr:
            values = (self._status().get(self.spec.supported_attr) or {}).get("value") or []
            opts = [str(v) for v in values]
        else:
            opts = list(self.spec.enum)
        cur = self._value()
        if cur is not None and str(cur) not in opts:  # keep the current value selectable
            opts.append(str(cur))
        return opts

    @property
    def current_option(self) -> str | None:
        v = self._value()
        return None if v is None else str(v)

    async def async_select_option(self, option: str) -> None:
        await self._send(option)


class OptionNumber(_Option, NumberEntity):
    _attr_mode = NumberMode.BOX

    def __init__(self, coord: SmartThingsAppliances, spec: OptionSpec) -> None:
        super().__init__(coord, spec)
        self._attr_native_min_value = spec.minimum
        self._attr_native_max_value = spec.maximum
        self._attr_native_step = spec.step
        self._attr_native_unit_of_measurement = spec.unit

    @property
    def native_value(self):
        v = self._value()
        try:
            return None if v is None else float(v)
        except (TypeError, ValueError):
            return None

    async def async_set_native_value(self, value: float) -> None:
        await self._send(value)


def option_entities(hass, coord: SmartThingsAppliances, kind: str) -> list:
    """kind: "select" or "number"."""
    if DOMAIN not in hass.data:
        return []
    cls = OptionSelect if kind == "select" else OptionNumber
    return [cls(coord, spec) for spec in discover(hass, coord) if spec.kind == kind]
