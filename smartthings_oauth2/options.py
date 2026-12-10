"""Every setting a device has that the official SmartThings integration gives no control for.

Found, not hand-listed: for each device, component and vendor capability (samsungce.*, custom.* and
the like: the standard ones are the official integration's job), SmartThings' own capability
definition says which attributes can be set (their "setter" command) and what values they take. An
attribute becomes
  * a select  -- its values come from a "supported..." list on the device, or the definition's enum;
  * a number  -- the definition gives a numeric range.
Nothing is created for a capability the official integration already has a control for, or for the
ones this integration handles by hand (programs, dry level, drying time, Cool Select+, auto cycle link).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.core import HomeAssistant

from .appliance import SmartThingsAppliances
from .official import official_has_control

# (capability, attribute) pairs with a hand-made entity already (select.py / appliance_entities.py)
HANDLED = {
    ("samsungce.washerCycle", "washerCycle"), ("samsungce.dryerCycle", "dryerCycle"),
    ("custom.supportedOptions", "course"), ("custom.dryerDryLevel", "dryerDryLevel"),
    ("samsungce.dryerDryingTime", "dryingTime"), ("custom.fridgeMode", "fridgeMode"),
    ("samsungce.dryerAutoCycleLink", "dryerAutoCycleLink"),
    # standalone.py
    ("custom.washerSpinLevel", "washerSpinLevel"), ("custom.washerWaterTemperature", "washerWaterTemperature"),
    ("custom.washerRinseCycles", "washerRinseCycles"), ("custom.dryerWrinklePrevent", "dryerWrinklePrevent"),
}
SCALAR = (str, int, float)


@dataclass(frozen=True)
class OptionSpec:
    device_id: str
    component: str
    capability: str
    attribute: str
    command: str
    arg_type: str                  # "string" / "integer" / "number"
    kind: str                      # "select" / "number"
    supported_attr: str | None = None
    enum: tuple = ()
    minimum: float | None = None
    maximum: float | None = None
    step: float = 1
    unit: str | None = None

    @property
    def unique_id(self) -> str:
        return f"{self.device_id}_{self.component}_{self.capability}_{self.attribute}_option"


def _norm(name: str) -> str:
    name = name.lower()
    name = name[len("supported"):] if name.startswith("supported") else name
    return name.rstrip("s")


def _value_schema(attr_def: dict) -> dict:
    return ((attr_def.get("schema") or {}).get("properties") or {}).get("value") or {}


def _arg_type(definition: dict, command: str) -> str | None:
    args = ((definition.get("commands") or {}).get(command) or {}).get("arguments") or []
    required = [a for a in args if not a.get("optional")]
    if len(required) != 1:
        return None
    kind = (required[0].get("schema") or {}).get("type")
    return kind if kind in ("string", "integer", "number") else None


def _supported_list(status: dict, attribute: str, setters: int) -> str | None:
    lists = [a for a, v in status.items()
             if a.lower().startswith("supported") and isinstance((v or {}).get("value"), list)
             and all(isinstance(x, SCALAR) for x in v["value"])]
    target = _norm(attribute)
    for a in lists:
        n = _norm(a)
        if n and (n in target or target in n):
            return a
    return lists[0] if len(lists) == 1 and setters == 1 else None


def discover(hass: HomeAssistant, coord: SmartThingsAppliances) -> list[OptionSpec]:
    specs: list[OptionSpec] = []
    for dev_id, dev in coord.all_devices.items():
        status_by_comp = (coord.data or {}).get(dev_id, {})
        for comp, caps in dev["components"].items():
            for cap, ver in caps:
                if "." not in cap:
                    continue
                definition = coord.capabilities.get(f"{cap}/{ver}")
                if not definition or official_has_control(hass, dev_id, comp, cap):
                    continue
                status = status_by_comp.get(comp, {}).get(cap, {})
                attrs = definition.get("attributes") or {}
                setters = [a for a, d in attrs.items() if d.get("setter")]
                for attribute in setters:
                    if (cap, attribute) in HANDLED or attribute not in status:
                        continue
                    command = attrs[attribute]["setter"]
                    arg_type = _arg_type(definition, command)
                    if arg_type is None:
                        continue
                    schema = _value_schema(attrs[attribute])
                    base = dict(device_id=dev_id, component=comp, capability=cap, attribute=attribute,
                                command=command, arg_type=arg_type)
                    supported = _supported_list(status, attribute, len(setters))
                    if supported:
                        specs.append(OptionSpec(**base, kind="select", supported_attr=supported))
                    elif schema.get("enum"):
                        specs.append(OptionSpec(**base, kind="select", enum=tuple(str(x) for x in schema["enum"])))
                    elif arg_type in ("integer", "number") and "minimum" in schema and "maximum" in schema:
                        specs.append(OptionSpec(
                            **base, kind="number", minimum=schema["minimum"], maximum=schema["maximum"],
                            step=1 if arg_type == "integer" else (schema.get("multipleOf") or 0.5),
                            unit=(status.get(attribute) or {}).get("unit")))
    return specs


def humanize(spec: OptionSpec) -> str:
    """dryerWrinklePrevent -> Dryer wrinkle prevent (plus the component when it isn't main)."""
    if spec.attribute == "switch":
        return "Power" if spec.component == "main" else f"Power ({spec.component})"
    words, cur = [], ""
    for ch in spec.attribute:
        if ch.isupper() and cur:
            words.append(cur)
            cur = ch.lower()
        else:
            cur += ch
    words.append(cur)
    name = " ".join(words).capitalize()
    return name if spec.component == "main" else f"{name} ({spec.component})"


def cast(spec: OptionSpec, value: Any) -> Any:
    if spec.arg_type == "integer":
        return int(float(value))
    if spec.arg_type == "number":
        return float(value)
    return str(value)
