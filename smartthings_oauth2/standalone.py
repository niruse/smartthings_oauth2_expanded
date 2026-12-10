"""The read-outs and controls Home Assistant's own SmartThings integration used to give for the washer,
dryer and fridge: machine / job state, completion time, energy, doors, temperatures, child lock, and
the run / pause / stop, spin, water temperature, rinse, wrinkle prevent, bubble soak, sabbath, power
cool / freeze controls.

Why they are here too (1.8.0, 2026-12-10): after Home Assistant 2026.12 the official integration
stopped loading until its account is linked again ("SmartThings subscription required"), and every
dashboard and automation built on its entities went unavailable. This integration reads the same
status with its own login (appliance.py), so it can serve them alone.

Entity ids are the official integration's: <domain>.<kind>_<key>, e.g. sensor.washer_machine_state,
binary_sensor.fridge_fridge_door, select.washer (run / pause / stop). States are spelled as the
official integration spelled them (run / pause / stop, snake_case job states, kWh), so cards and
automations built on it work unchanged. This is for a Home Assistant WITHOUT the official
integration: with both installed the ids clash and Home Assistant adds _2 to ours.
"""
from __future__ import annotations

import logging
import re
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.components.select import SelectEntity
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory, UnitOfEnergy, UnitOfPower, UnitOfTemperature
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .appliance import SmartThingsAppliances
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
MACHINE_STATES = ["stop", "run", "pause"]
# raw value -> state, copied from the official integration (the rest is plain snake_case)
JOB_STATE_MAP = {"airWash": "air_wash", "airwash": "air_wash", "aIRinse": "ai_rinse", "aISpin": "ai_spin",
                 "aIWash": "ai_wash", "aIDrying": "ai_drying", "internalCare": "internal_care",
                 "continuousDehumidifying": "continuous_dehumidifying",
                 "thawingFrozenInside": "thawing_frozen_inside", "delayWash": "delay_wash",
                 "weightSensing": "weight_sensing", "freezeProtection": "freeze_protection",
                 "preDrain": "pre_drain", "preWash": "pre_wash", "prewash": "pre_wash",
                 "wrinklePrevent": "wrinkle_prevent", "unknown": None}
REPORT = {  # field of powerConsumptionReport -> (device class, unit, state class, negative allowed)
    "energy": (SensorDeviceClass.ENERGY, UnitOfEnergy.KILO_WATT_HOUR, SensorStateClass.TOTAL_INCREASING, False),
    "deltaEnergy": (SensorDeviceClass.ENERGY, UnitOfEnergy.KILO_WATT_HOUR, SensorStateClass.TOTAL, True),
    "powerEnergy": (SensorDeviceClass.ENERGY, UnitOfEnergy.KILO_WATT_HOUR, SensorStateClass.TOTAL, True),
    "energySaved": (SensorDeviceClass.ENERGY, UnitOfEnergy.KILO_WATT_HOUR, SensorStateClass.TOTAL_INCREASING, False),
    "power": (SensorDeviceClass.POWER, UnitOfPower.WATT, SensorStateClass.MEASUREMENT, True),
}


def snake(value: Any) -> str | None:
    """weightSensing -> weight_sensing, aIDrying -> ai_drying, rinseHold -> rinse_hold, 1400 -> 1400."""
    if value is None:
        return None
    text = str(value)
    if text.startswith("aI") and len(text) > 2 and text[2].isupper():
        text = "ai" + text[2:]
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", text).lower()


class _Own(CoordinatorEntity[SmartThingsAppliances]):
    _attr_has_entity_name = False
    DOMAIN_NAME = ""

    def __init__(self, coord: SmartThingsAppliances, kind: str, key: str, name: str, cap: str, attr: str,
                 comp: str = "main", icon: str | None = None) -> None:
        super().__init__(coord)
        self.kind, self.cap, self.attr, self.comp = kind, cap, attr, comp
        dev = coord.devices[kind]
        self._attr_unique_id = f"{dev['id']}_{comp}_{cap}_{attr}_{key}_own"
        self._attr_name = f"{kind.capitalize()} {name}"
        if icon:
            self._attr_icon = icon
        # the official integration's ids, so dashboards and automations built on it keep working
        self.entity_id = f"{self.DOMAIN_NAME}.{kind}" if key == "machine" else f"{self.DOMAIN_NAME}.{kind}_{key}"
        self._attr_device_info = {"identifiers": {(DOMAIN, dev["id"])}, "name": dev["label"],
                                  "manufacturer": "Samsung"}

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.has(self.kind)

    @property
    def raw(self) -> Any:
        return self.coordinator.value(self.kind, self.cap, self.attr, self.comp)

    def other(self, attr: str) -> Any:
        return self.coordinator.value(self.kind, self.cap, attr, self.comp)

    async def send(self, command: str, arguments: list | None = None, check_remote: bool = False) -> None:
        await self.coordinator.async_command(self.kind, self.cap, command, arguments or [], self.comp,
                                             check_remote, block_running=False)


# --- sensors -----------------------------------------------------------------------------------

class EnumSensor(_Own, SensorEntity):
    DOMAIN_NAME = "sensor"

    @property
    def native_value(self):
        raw = self.raw
        return JOB_STATE_MAP[raw] if isinstance(raw, str) and raw in JOB_STATE_MAP else snake(raw)


class TimeSensor(_Own, SensorEntity):
    DOMAIN_NAME = "sensor"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self):
        try:
            return dt_util.parse_datetime(str(self.raw)) if self.raw else None
        except (ValueError, TypeError):
            return None


class ReportSensor(_Own, SensorEntity):
    """One number out of powerConsumptionReport.powerConsumption (energy is in Wh there)."""

    DOMAIN_NAME = "sensor"
    _attr_suggested_display_precision = 2

    def __init__(self, coord, kind, key, name, field) -> None:
        super().__init__(coord, kind, key, name, "powerConsumptionReport", "powerConsumption")
        self.field = field
        (self._attr_device_class, self._attr_native_unit_of_measurement,
         self._attr_state_class, self.negative) = REPORT[field]

    @property
    def native_value(self):
        report = self.raw
        value = report.get(self.field) if isinstance(report, dict) else None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        if self.field == "power":
            return value
        if value < 0 and not self.negative:
            return None
        return value / 1000

    @property
    def extra_state_attributes(self):
        report = self.raw
        if self.field != "power" or not isinstance(report, dict):
            return None
        return {f"power_consumption_{k}": report[k] for k in ("start", "end") if report.get(k) is not None}


class TemperatureSensor(_Own, SensorEntity):
    DOMAIN_NAME = "sensor"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self):
        return self.raw if isinstance(self.raw, (int, float)) else None


# --- binary sensors ----------------------------------------------------------------------------

class OnWhen(_Own, BinarySensorEntity):
    DOMAIN_NAME = "binary_sensor"

    def __init__(self, coord, kind, key, name, cap, attr, on_value, comp="main", device_class=None, icon=None):
        super().__init__(coord, kind, key, name, cap, attr, comp, icon)
        self.on_value = on_value
        if device_class:
            self._attr_device_class = device_class

    @property
    def is_on(self):
        return None if self.raw is None else str(self.raw).lower() == self.on_value


# --- controls ----------------------------------------------------------------------------------

class MachineState(_Own, SelectEntity):
    """Run / pause / stop. Samsung only takes it while Smart Control is on (checked first)."""

    DOMAIN_NAME = "select"

    @property
    def options(self) -> list[str]:
        values = self.other("supportedMachineStates")
        return [str(v) for v in values] if isinstance(values, list) and values else MACHINE_STATES

    @property
    def current_option(self):
        value = self.raw
        return value if value in self.options else None

    async def async_select_option(self, option: str) -> None:
        await self.send("setMachineState", [option], check_remote=True)


class ListSelect(_Own, SelectEntity):
    """A setting whose values the machine lists itself (supported...)."""

    DOMAIN_NAME = "select"

    def __init__(self, coord, kind, key, name, cap, attr, supported, command, icon=None, remote=False) -> None:
        super().__init__(coord, kind, key, name, cap, attr, icon=icon)
        self.supported, self.command, self.remote = supported, command, remote

    def _codes(self) -> list:
        values = self.other(self.supported)
        return [str(v) for v in values] if isinstance(values, list) else []

    @property
    def options(self) -> list[str]:
        out = [snake(c) for c in self._codes()]
        current = snake(self.raw)
        if current and current not in out:
            out.append(current)
        return out

    @property
    def current_option(self):
        return snake(self.raw)

    async def async_select_option(self, option: str) -> None:
        code = next((c for c in self._codes() if snake(c) == option), option)
        await self.send(self.command, [code], check_remote=self.remote)


class SettingNumber(_Own, NumberEntity):
    DOMAIN_NAME = "number"

    def __init__(self, coord, kind, key, name, cap, attr, command, low, high, comp="main", as_text=False,
                 temperature=False, icon=None, supported=None, unit=None) -> None:
        super().__init__(coord, kind, key, name, cap, attr, comp, icon)
        self.command, self.low, self.high, self.as_text = command, low, high, as_text
        self.supported = supported
        if temperature:
            self._attr_device_class = "temperature"
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
        if supported:  # as the official rinse-cycles number: a box, under configuration
            self._attr_mode = NumberMode.BOX
            self._attr_entity_category = EntityCategory.CONFIG
        if unit:
            self._attr_native_unit_of_measurement = unit

    def _limits(self) -> list[int]:
        if not self.supported:
            return []
        try:
            return [int(float(v)) for v in (self.other(self.supported) or [])]
        except (ValueError, TypeError):
            return []

    @property
    def native_step(self) -> float:
        value = self._range().get("step")
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else 1

    def _range(self) -> dict:
        rng = self.other("coolingSetpointRange")
        return rng if isinstance(rng, dict) else {}

    @property
    def native_min_value(self) -> float:
        limits = self._limits()
        if limits:
            return min(limits)
        value = self._range().get("minimum")
        return value if isinstance(value, (int, float)) else self.low

    @property
    def native_max_value(self) -> float:
        limits = self._limits()
        if limits:
            return max(limits)
        value = self._range().get("maximum")
        return value if isinstance(value, (int, float)) else self.high

    @property
    def native_value(self):
        try:
            return int(float(self.raw))  # state "3", not "3.0", as the official numbers
        except (ValueError, TypeError):
            return None

    async def async_set_native_value(self, value: float) -> None:
        number = int(round(value))
        await self.send(self.command, [str(number) if self.as_text else number])


class SettingSwitch(_Own, SwitchEntity):
    DOMAIN_NAME = "switch"

    def __init__(self, coord, kind, key, name, cap, attr, on_cmd, off_cmd, comp="main", icon=None) -> None:
        super().__init__(coord, kind, key, name, cap, attr, comp, icon)
        self.on_cmd, self.off_cmd = on_cmd, off_cmd   # (command, arguments)

    @property
    def is_on(self):
        return None if self.raw is None else str(self.raw).lower() in ("on", "true")

    async def async_turn_on(self, **kwargs) -> None:
        await self.send(*self.on_cmd)

    async def async_turn_off(self, **kwargs) -> None:
        await self.send(*self.off_cmd)


# --- what exists -------------------------------------------------------------------------------

def _build(coord: SmartThingsAppliances) -> dict[str, list]:
    out: dict[str, list] = {"sensor": [], "binary_sensor": [], "select": [], "number": [], "switch": []}
    for kind in ("washer", "dryer"):
        if kind not in coord.devices:
            continue
        op = f"{kind}OperatingState"
        out["sensor"] += [
            EnumSensor(coord, kind, "machine_state", "machine state", op, "machineState", icon="mdi:state-machine"),
            EnumSensor(coord, kind, "job_state", "job state", op, f"{kind}JobState", icon="mdi:progress-wrench"),
            TimeSensor(coord, kind, "completion_time", "completion time", op, "completionTime"),
            ReportSensor(coord, kind, "energy", "energy", "energy"),
            ReportSensor(coord, kind, "power", "power", "power"),
            ReportSensor(coord, kind, "energy_difference", "energy difference", "deltaEnergy"),
            ReportSensor(coord, kind, "power_energy", "power energy", "powerEnergy"),
            ReportSensor(coord, kind, "energy_saved", "energy saved", "energySaved"),
        ]
        out["binary_sensor"] += [
            OnWhen(coord, kind, "child_lock", "child lock", "samsungce.kidsLock", "lockState", "locked",
                   icon="mdi:lock-outline"),
            OnWhen(coord, kind, "remote_control", "remote control", "remoteControlStatus", "remoteControlEnabled",
                   "true", icon="mdi:remote"),
            OnWhen(coord, kind, "power", "power", "switch", "switch", "on",
                   device_class=BinarySensorDeviceClass.POWER),
        ]
        out["select"].append(MachineState(coord, kind, "machine", "start stop", op, "machineState", icon="mdi:play-pause"))
    if "washer" in coord.devices:
        out["select"] += [
            ListSelect(coord, "washer", "spin_level", "spin level", "custom.washerSpinLevel", "washerSpinLevel",
                       "supportedWasherSpinLevel", "setWasherSpinLevel", "mdi:rotate-3d-variant"),
            ListSelect(coord, "washer", "water_temperature", "water temperature", "custom.washerWaterTemperature",
                       "washerWaterTemperature", "supportedWasherWaterTemperature", "setWasherWaterTemperature",
                       "mdi:thermometer-water", remote=True),
        ]
        out["number"].append(SettingNumber(coord, "washer", "rinse_cycles", "rinse cycles", "custom.washerRinseCycles",
                                           "washerRinseCycles", "setWasherRinseCycles", 0, 5, as_text=True,
                                           icon="mdi:waves", supported="supportedWasherRinseCycles",
                                           unit="cycles"))
        out["switch"].append(SettingSwitch(coord, "washer", "bubble_soak", "bubble soak", "samsungce.washerBubbleSoak",
                                           "status", ("on",), ("off",), icon="mdi:chart-bubble"))
    if "dryer" in coord.devices:
        out["binary_sensor"].append(OnWhen(coord, "dryer", "wrinkle_prevent_active", "wrinkle prevent active",
                                           "custom.dryerWrinklePrevent", "operatingState", "running",
                                           icon="mdi:iron-outline"))
        out["switch"].append(SettingSwitch(coord, "dryer", "wrinkle_prevent", "wrinkle prevent",
                                           "custom.dryerWrinklePrevent", "dryerWrinklePrevent",
                                           ("setDryerWrinklePrevent", ["on"]), ("setDryerWrinklePrevent", ["off"]),
                                           icon="mdi:iron-outline"))
    if "fridge" in coord.devices:
        door = BinarySensorDeviceClass.DOOR
        out["binary_sensor"] += [
            OnWhen(coord, "fridge", "fridge_door", "fridge door", "contactSensor", "contact", "open", "cooler", door),
            OnWhen(coord, "fridge", "freezer_door", "freezer door", "contactSensor", "contact", "open", "freezer", door),
            OnWhen(coord, "fridge", "coolselect_door", "CoolSelect+ door", "contactSensor", "contact", "open",
                   "cvroom", door),
        ]
        out["sensor"] += [
            TemperatureSensor(coord, "fridge", "fridge_temperature", "fridge temperature", "temperatureMeasurement",
                              "temperature", "cooler"),
            TemperatureSensor(coord, "fridge", "freezer_temperature", "freezer temperature", "temperatureMeasurement",
                              "temperature", "freezer"),
        ]
        out["number"] += [
            SettingNumber(coord, "fridge", "fridge_temperature", "fridge temperature", "thermostatCoolingSetpoint",
                          "coolingSetpoint", "setCoolingSetpoint", 1, 7, "cooler", temperature=True),
            SettingNumber(coord, "fridge", "freezer_temperature", "freezer temperature", "thermostatCoolingSetpoint",
                          "coolingSetpoint", "setCoolingSetpoint", -23, -15, "freezer", temperature=True),
        ]
        out["switch"] += [
            SettingSwitch(coord, "fridge", "sabbath_mode", "sabbath mode", "samsungce.sabbathMode", "status",
                          ("on",), ("off",), icon="mdi:candelabra"),
            SettingSwitch(coord, "fridge", "power_cool", "power cool", "samsungce.powerCool", "activated",
                          ("activate",), ("deactivate",), icon="mdi:snowflake"),
            SettingSwitch(coord, "fridge", "power_freeze", "power freeze", "samsungce.powerFreeze", "activated",
                          ("activate",), ("deactivate",), icon="mdi:snowflake-alert"),
        ]
    return out


def _listed(coord: SmartThingsAppliances, ent: _Own) -> bool:
    """The device really lists this capability on this component."""
    dev = coord.all_devices.get(coord.device_id(ent.kind), {})
    return any(cap == ent.cap for cap, _ver in dev.get("components", {}).get(ent.comp, []))


def standalone_entities(coord: SmartThingsAppliances, domain: str) -> list:
    """Never raises: a mistake here must not take the integration's other entities down."""
    try:
        return [e for e in _build(coord)[domain] if _listed(coord, e)]
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Could not build the stand-alone %s entities", domain)
        return []
