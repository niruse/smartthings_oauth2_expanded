"""Read-outs and switches from the appliance coordinator that the official SmartThings integration
leaves out: cycle progress, minutes left, delay-end countdown and the planned phases (washer/dryer),
the fridge's own alarm list, and the dryer's auto cycle link (washer -> dryer program hand-off)."""
from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.components.switch import SwitchEntity
from homeassistant.const import PERCENTAGE, UnitOfTime
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .appliance import SmartThingsAppliances
from .const import DOMAIN

OP = {"washer": "samsungce.washerOperatingState", "dryer": "samsungce.dryerOperatingState"}
DELAY = {"washer": "samsungce.washerDelayEnd", "dryer": "samsungce.dryerDelayEnd"}


class _Entity(CoordinatorEntity[SmartThingsAppliances]):
    def __init__(self, coord: SmartThingsAppliances, kind: str, key: str, name: str, icon: str) -> None:
        super().__init__(coord)
        self.kind = kind
        dev = coord.devices[kind]
        self._attr_unique_id = f"{dev['id']}_{key}"
        self._attr_name = name
        self._attr_translation_key = key
        self._attr_icon = icon
        self._attr_device_info = {"identifiers": {(DOMAIN, dev["id"])}, "name": dev["label"] + " (commands)",
                                  "manufacturer": "Samsung"}

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.has(self.kind)

    def v(self, cap: str, attr: str, component: str = "main"):
        return self.coordinator.value(self.kind, cap, attr, component)


class RemainingTime(_Entity, SensorEntity):
    """Minutes left in the cycle, as the machine counts them; phases planned for it as attributes."""

    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_device_class = SensorDeviceClass.DURATION

    def __init__(self, coord, kind) -> None:
        super().__init__(coord, kind, "remaining_time", f"{kind.capitalize()} remaining time", "mdi:timer-sand")

    @property
    def native_value(self):
        return self.v(OP[self.kind], "remainingTime")

    @property
    def extra_state_attributes(self):
        phases = self.v(OP[self.kind], "scheduledPhases") or self.v(OP[self.kind], "scheduledJobs") or []
        return {"operating_state": self.v(OP[self.kind], "operatingState"),
                "phase": self.v(OP[self.kind], "washerJobPhase" if self.kind == "washer" else "dryerJobState"),
                "remaining_text": self.v(OP[self.kind], "remainingTimeStr"),
                "phases": [{"name": p.get("phaseName") or p.get("jobName"), "minutes": p.get("timeInMin")}
                           for p in phases]}


class Progress(_Entity, SensorEntity):
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coord, kind) -> None:
        super().__init__(coord, kind, "progress", f"{kind.capitalize()} progress", "mdi:progress-clock")

    @property
    def native_value(self):
        return self.v(OP[self.kind], "progress")


class DelayEnd(_Entity, SensorEntity):
    """Delay End: minutes until the cycle is due to finish when it was started with a delay (0 = none)."""

    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_device_class = SensorDeviceClass.DURATION

    def __init__(self, coord, kind) -> None:
        super().__init__(coord, kind, "delay_end", f"{kind.capitalize()} delay end", "mdi:clock-end")

    @property
    def native_value(self):
        return self.v(DELAY[self.kind], "remainingTime")

    @property
    def extra_state_attributes(self):
        return {"minimum_minutes": self.v(DELAY[self.kind], "minimumReservableTime")}


class DryerSheets(_Entity, SensorEntity):
    """Dryer sheets left, as entered in the SmartThings app (Laundry supplies)."""

    def __init__(self, coord, kind) -> None:
        super().__init__(coord, kind, "dryer_sheets", "Dryer sheets", "mdi:layers-outline")

    @property
    def native_value(self):
        return self.v("samsungce.detergentState", "remainingAmount")

    @property
    def extra_state_attributes(self):
        return {"type": self.v("samsungce.detergentState", "detergentType"),
                "per_cycle": self.v("samsungce.detergentState", "dosage"),
                "order_alert": self.v("samsungce.detergentOrder", "alarmEnabled"),
                "order_threshold": self.v("samsungce.detergentOrder", "orderThreshold")}


class FridgeAlerts(_Entity, SensorEntity):
    """How many alarms the fridge itself is raising right now (list in attributes)."""

    def __init__(self, coord, kind) -> None:
        super().__init__(coord, kind, "alerts", "Fridge alerts", "mdi:fridge-alert-outline")

    @property
    def native_value(self):
        return len(self.coordinator.fridge_alarms())

    @property
    def extra_state_attributes(self):
        return {"alarms": self.coordinator.fridge_alarms(),
                "sabbath": self.v("samsungce.sabbathMode", "status"),
                "zone": self.v("samsungce.fridgeZoneInfo", "name", "cvroom")}


class AutoCycleLink(_Entity, SwitchEntity):
    """Dryer auto cycle link: the dryer picks the program matching the washer's last wash."""

    def __init__(self, coord, kind) -> None:
        super().__init__(coord, kind, "auto_cycle_link", "Dryer auto cycle link", "mdi:link-variant")

    @property
    def is_on(self):
        v = self.v("samsungce.dryerAutoCycleLink", "dryerAutoCycleLink")
        return None if v is None else v == "on"

    async def _set(self, on: bool) -> None:
        await self.coordinator.async_command(self.kind, "samsungce.dryerAutoCycleLink", "setDryerAutoCycleLink",
                                             ["on" if on else "off"])

    async def async_turn_on(self, **kwargs) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs) -> None:
        await self._set(False)


def appliance_sensors(coord: SmartThingsAppliances) -> list:
    out = []
    for kind in ("washer", "dryer"):
        if kind in coord.devices:
            out += [RemainingTime(coord, kind), Progress(coord, kind), DelayEnd(coord, kind)]
    if "dryer" in coord.devices:
        out.append(DryerSheets(coord, "dryer"))
    if "fridge" in coord.devices:
        out.append(FridgeAlerts(coord, "fridge"))
    return out
