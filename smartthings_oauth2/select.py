"""Program (course) for washer and dryer, dryer dry level and drying time, and the fridge's Cool
Select+ drawer mode -- the settings the official SmartThings integration does not expose. Writes go
through appliance.py. Options are SmartThings codes; HA shows them translated (translations/*.json)."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .appliance import CYCLE_CAP, SmartThingsAppliances
from .const import DOMAIN
from .courses import COOLSELECT, course_name


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coord: SmartThingsAppliances = hass.data[DOMAIN]["appliances"]
    entities = [ProgramSelect(coord, kind) for kind in coord.devices if kind in CYCLE_CAP]
    if "dryer" in coord.devices:
        entities += [
            OptionSelect(coord, "dryer", "dry_level", "Dryer dry level", "mdi:water-percent",
                         "custom.dryerDryLevel", "dryerDryLevel", "supportedDryerDryLevel", "setDryerDryLevel"),
            OptionSelect(coord, "dryer", "drying_time", "Dryer drying time", "mdi:timer-outline",
                         "samsungce.dryerDryingTime", "dryingTime", "supportedDryingTime", "setDryingTime"),
        ]
    if "fridge" in coord.devices:
        entities.append(CoolSelectMode(coord, "fridge"))
    # every other setting of every device that the official integration has no control for
    from .option_entities import option_entities

    entities += option_entities(hass, coord, "select")
    from .standalone import standalone_entities

    entities += standalone_entities(coord, "select")
    async_add_entities(entities)


class _Base(CoordinatorEntity[SmartThingsAppliances], SelectEntity):
    def __init__(self, coord: SmartThingsAppliances, kind: str) -> None:
        super().__init__(coord)
        self.kind = kind
        dev = coord.devices[kind]
        self._attr_device_info = {"identifiers": {(DOMAIN, dev["id"])}, "name": dev["label"],
                                  "manufacturer": "Samsung"}

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.has(self.kind)

    @property
    def extra_state_attributes(self):
        return {"remote_control": self.coordinator.remote_enabled(self.kind)}


def _defaults(cycle: dict) -> dict:
    """A program's default settings, flattened: {"waterTemperature": "40", "spinLevel": "1400", ...}."""
    return {k: (v or {}).get("default") for k, v in (cycle.get("supportedOptions") or {}).items()}


class ProgramSelect(_Base):
    """Program list from the machine's supportedCycles; option = lower-case course code."""

    def __init__(self, coord: SmartThingsAppliances, kind: str) -> None:
        super().__init__(coord, kind)
        self._cap, self._attr, self._cmd = CYCLE_CAP[kind]
        self._attr_unique_id = f"{coord.devices[kind]['id']}_program"
        self._attr_name = f"{kind.capitalize()} program"
        self._attr_translation_key = f"{kind}_program"
        self._attr_icon = "mdi:washing-machine" if kind == "washer" else "mdi:tumble-dryer"

    def _cycles(self) -> list[dict]:
        return self.coordinator.value(self.kind, self._cap, "supportedCycles") or []

    def _table(self) -> str:
        ref = self.coordinator.value(self.kind, self._cap, "referenceTable") or {}
        return ref.get("id", "")

    @property
    def options(self) -> list[str]:
        return [str(c.get("cycle", "")).lower() for c in self._cycles()]

    @property
    def current_option(self) -> str | None:
        cur = str(self.coordinator.value(self.kind, self._cap, self._attr) or "")
        code = cur.rsplit("_", 1)[-1].lower()
        return code if code in self.options else None

    @property
    def extra_state_attributes(self):
        table = self._table()
        progs = {str(c.get("cycle", "")).lower(): _defaults(c) for c in self._cycles()}
        cur = self.current_option
        return {**super().extra_state_attributes, "table": table,
                "program_name": course_name(self.kind, table, cur) if cur else None,
                "defaults": progs.get(cur) if cur else None,
                "programs": progs}

    async def async_select_option(self, option: str) -> None:
        for c in self._cycles():
            if str(c.get("cycle", "")).lower() == option.lower():
                # A setting, not a start: allowed with Smart Control off, like the app's
                # "Send to dryer". Start still needs Smart Control.
                # Measured live 2026-11-14 on the dryer with Smart Control off: setDryerCycle
                # ("Table_03_Course_1F") answers COMPLETED and changes NOTHING; the app sends
                # custom.supportedOptions.setCourse("1F"), which the machine applies at once
                # (dryerCycle, course and hca mode all follow). Use it whenever the machine
                # has that capability; the old command stays only as a fallback.
                if self.coordinator.value(self.kind, "custom.supportedOptions", "course") is not None:
                    await self.coordinator.async_command(
                        self.kind, "custom.supportedOptions", "setCourse", [str(c["cycle"])], check_remote=False)
                    return
                table = self._table()
                arg = f"{table}_Course_{c['cycle']}" if table else c["cycle"]
                await self.coordinator.async_command(self.kind, self._cap, self._cmd, [arg], check_remote=False)
                return
        raise ValueError(f"Unknown {self.kind} program {option}")


class OptionSelect(_Base):
    def __init__(self, coord, kind, key, name, icon, cap, attr, supported_attr, cmd) -> None:
        super().__init__(coord, kind)
        self._cap, self._attr, self._sup, self._cmd = cap, attr, supported_attr, cmd
        self._attr_unique_id = f"{coord.devices[kind]['id']}_{key}"
        self._attr_name = name
        self._attr_translation_key = key
        self._attr_icon = icon

    @property
    def options(self) -> list[str]:
        return [str(o) for o in (self.coordinator.value(self.kind, self._cap, self._sup) or [])]

    @property
    def current_option(self) -> str | None:
        v = self.coordinator.value(self.kind, self._cap, self._attr)
        return str(v) if v is not None and str(v) in self.options else None

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_command(self.kind, self._cap, self._cmd, [option], check_remote=False)


class CoolSelectMode(_Base):
    """Cool Select+ (FlexZone) drawer: freezer / soft freeze / chill / cool (component "cvroom")."""

    _comp = "cvroom"

    def __init__(self, coord: SmartThingsAppliances, kind: str) -> None:
        super().__init__(coord, kind)
        self._attr_unique_id = f"{coord.devices[kind]['id']}_coolselect"
        self._attr_name = "Fridge Cool Select+"
        self._attr_translation_key = "coolselect"
        self._attr_icon = "mdi:fridge-variant-outline"

    def _supported(self) -> list[str]:
        return self.coordinator.value(self.kind, "custom.fridgeMode", "supportedFridgeModes", self._comp) or []

    @property
    def options(self) -> list[str]:
        return [COOLSELECT[m] for m in self._supported() if m in COOLSELECT]

    @property
    def current_option(self) -> str | None:
        return COOLSELECT.get(self.coordinator.value(self.kind, "custom.fridgeMode", "fridgeMode", self._comp))

    async def async_select_option(self, option: str) -> None:
        raw = next((k for k, v in COOLSELECT.items() if v == option), None)
        if raw is None:
            raise ValueError(f"Unknown Cool Select+ mode {option}")
        await self.coordinator.async_command(self.kind, "custom.fridgeMode", "setFridgeMode", [raw], self._comp)
