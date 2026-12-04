"""Status of and commands to every SmartThings device.

Where it gets things, best first:
  * token  -- Home Assistant's own SmartThings integration (official.py), else this integration's own
              OAuth login (storage.TokenStore, refreshed by sensor.py);
  * status -- the official integration's live, pushed status: no API calls. Without it, REST polling.

On top of the official integration this adds what it leaves out: the washer/dryer program (course), the
dryer's dry level / drying time, cycle progress / remaining time / delay end, the dryer's auto cycle
link, the fridge's Cool Select+ drawer and alarm feed (select.py, appliance_entities.py) -- and, for
every device, every Samsung-specific setting the official integration has no control for, found from
SmartThings' own capability definitions (options.py). `smartthings_oauth2.send_command` is there for
anything else.

Samsung only accepts some commands while "remote control" (Smart Control on the panel) is enabled;
that is checked first so a refusal comes back as a readable error, not a silent no-op.
"""
from __future__ import annotations

import json
import logging
from datetime import timedelta
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import CONF_EXCLUDE_DEVICES, CONF_EXCLUDE_NAMES, DOMAIN
from .official import OFFICIAL, official_status, official_token
from .storage import TokenStore

_LOGGER = logging.getLogger(__name__)
API = "https://api.smartthings.com/v1"
LIVE = timedelta(seconds=30)    # re-read the official integration's pushed status (no API call)
POLL = timedelta(minutes=5)     # without it: poll each device's status over REST
DEVICE_CHECK = timedelta(minutes=30)  # look for devices added in SmartThings (1 call: ~1,440 a month)
EVENT_NEW_DEVICE = f"{DOMAIN}_new_device"


def announce_new_device(hass: HomeAssistant, device: dict) -> None:
    """A device was added in SmartThings: an event (automations send it on) and a notification in HA."""
    label = device.get("label") or device.get("name") or device["deviceId"]
    data = {
        "device_id": device["deviceId"],
        "label": label,
        "name": device.get("name"),
        "manufacturer": device.get("manufacturerName"),
        "type": device.get("type"),
        "capabilities": sorted({c["id"] for comp in device.get("components", []) for c in comp.get("capabilities", [])}),
    }
    _LOGGER.info("New SmartThings device: %s (%s)", label, device["deviceId"])
    hass.bus.async_fire(EVENT_NEW_DEVICE, data)
    persistent_notification.async_create(
        hass,
        f"**{label}** נוסף ל-SmartThings ({data['manufacturer'] or data['name'] or 'יצרן לא ידוע'}).\n\n"
        "האינטגרציות נטענות מחדש כדי להוסיף את הישויות וההגדרות שלו.\n\n"
        f"{label} was added to SmartThings; its entities and settings are being added.",
        title="SmartThings: מכשיר חדש · new device",
        notification_id=f"{DOMAIN}_new_{device['deviceId']}",
    )

# Which SmartThings capability carries the program, per kind of appliance.
CYCLE_CAP = {"washer": ("samsungce.washerCycle", "washerCycle", "setWasherCycle"),
             "dryer": ("samsungce.dryerCycle", "dryerCycle", "setDryerCycle")}


def _drop_disabled(components: dict) -> dict:
    """Samsung lists capabilities and components a model doesn't really have as "disabled": leave them
    out, as the official integration does."""
    main = components.get("main", {})
    gone = (main.get("custom.disabledComponents", {}).get("disabledComponents") or {}).get("value") or []
    out = {}
    for comp, caps in components.items():
        if comp in gone:
            continue
        off = (caps.get("custom.disabledCapabilities", {}).get("disabledCapabilities") or {}).get("value") or []
        out[comp] = {cap: attrs for cap, attrs in caps.items() if cap not in off}
    return out


class SmartThingsAppliances(DataUpdateCoordinator[dict[str, dict]]):
    """Status of every device: {device_id: {component: {capability: {attribute: {"value": ...}}}}}."""

    def __init__(self, hass: HomeAssistant, tokens: TokenStore, entry: ConfigEntry | None = None) -> None:
        super().__init__(hass, _LOGGER, name="smartthings_oauth2 devices", update_interval=POLL)
        self.tokens = tokens
        self.entry = entry
        self._known_store = Store(hass, 1, f"{DOMAIN}.known_devices")
        self._listed_at = None                   # when the device list was last asked for
        self.devices: dict[str, dict] = {}       # kind ("washer"/"dryer"/"fridge") -> {"id", "label"}
        self.all_devices: dict[str, dict] = {}   # device_id -> {"label", "components": {comp: [(cap, ver)]}}
        self.listed: dict[str, str] = {}         # every device in the account, excluded ones too -> label
        self.capabilities: dict[str, dict | None] = {}  # "cap/version" -> SmartThings definition
        self._cap_store = Store(hass, 1, f"{DOMAIN}.capabilities")
        self.live = False                        # status comes from the official integration

    # --- API ---------------------------------------------------------------------------------

    async def _token(self) -> str:
        token = await official_token(self.hass) or (self.tokens.access_token if self.tokens else None)
        if not token:
            raise HomeAssistantError("No SmartThings access token yet (see sensor.smartthings_sensor)")
        return token

    async def _request(self, method: str, path: str, body: Any = None) -> Any:
        session = async_get_clientsession(self.hass)
        headers = {"Authorization": "Bearer " + await self._token()}
        url = path if path.startswith("https://") else API + path
        async with session.request(method, url, headers=headers, json=body, timeout=20) as resp:
            text = await resp.text()
            try:
                data = json.loads(text) if text else {}
            except ValueError:
                data = {"raw": text[:300]}
            if resp.status >= 400:
                raise HomeAssistantError(f"SmartThings {method} {path}: HTTP {resp.status} {json.dumps(data)[:300]}")
            return data

    # --- discovery (once) --------------------------------------------------------------------

    async def _list_devices(self) -> list[dict]:
        items, url = [], "/devices"
        while url:
            page = await self._request("GET", url)
            items += page.get("items", [])
            url = ((page.get("_links") or {}).get("next") or {}).get("href")
        self._listed_at = dt_util.utcnow()
        return items

    async def async_discover(self) -> None:
        """Every device and its capabilities (1 call, plus one per capability never seen before)."""
        items = await self._list_devices()
        self._take(items)
        await self._async_load_capabilities()
        # added while Home Assistant was off: everything picks it up on this start, just tell
        await self._async_note_new(items, reload=False)

    async def _async_check_devices(self) -> None:
        """Every DEVICE_CHECK: has a device been added in SmartThings? (1 call)"""
        await self._async_note_new(await self._list_devices(), reload=True)

    async def _async_note_new(self, items: list[dict], reload: bool) -> list[dict]:
        """Alert about devices never seen before. The first run only records what is there."""
        stored = await self._known_store.async_load()
        ids = {d["deviceId"] for d in items}
        if stored is None:
            await self._known_store.async_save({"ids": sorted(ids)})
            return []
        known = set(stored.get("ids", []))
        new = [d for d in items if d["deviceId"] not in known]
        if not new:
            return []
        # known only grows: a device that drops off the list (offline, or briefly missing) and comes
        # back is not "new" again
        await self._known_store.async_save({"ids": sorted(known | ids)})
        new = [d for d in new if not self.excluded(d)]
        if not new:
            return []
        for d in new:
            announce_new_device(self.hass, d)
        if reload:
            # the official integration only learns about new devices when it loads; then ours
            for entry in self.hass.config_entries.async_entries(OFFICIAL):
                self.hass.config_entries.async_schedule_reload(entry.entry_id)
            if self.entry is not None:
                self.hass.config_entries.async_schedule_reload(self.entry.entry_id)
        return new

    def excluded(self, device: dict) -> bool:
        """On the exclude list (Configure): by device, or by a word in its name or label."""
        opts = self.entry.options if self.entry is not None else {}
        if device["deviceId"] in (opts.get(CONF_EXCLUDE_DEVICES) or []):
            return True
        text = f"{device.get('label') or ''} {device.get('name') or ''}".lower()
        words = [w.strip().lower() for w in (opts.get(CONF_EXCLUDE_NAMES) or "").split(",") if w.strip()]
        return any(w in text for w in words)

    def _take(self, items: list[dict]) -> None:
        for d in items:
            label = d.get("label") or d.get("name") or d["deviceId"]
            self.listed[d["deviceId"]] = label
            if self.excluded(d):
                continue
            comps = {c["id"]: [(cap["id"], cap.get("version", 1)) for cap in c.get("capabilities", [])]
                     for c in d.get("components", [])}
            self.all_devices[d["deviceId"]] = {"label": label, "components": comps}
            caps = {cap for lst in comps.values() for cap, _v in lst}
            kinds = [k for k, (cap, _a, _c) in CYCLE_CAP.items() if cap in caps]
            if "refrigeration" in caps:
                kinds.append("fridge")
            for kind in kinds:
                self.devices.setdefault(kind, {"id": d["deviceId"], "label": label})

    async def _async_load_capabilities(self) -> None:
        self.capabilities = await self._cap_store.async_load() or {}
        wanted = {f"{cap}/{ver}" for dev in self.all_devices.values()
                  for lst in dev["components"].values() for cap, ver in lst if "." in cap}
        missing = sorted(wanted - set(self.capabilities))
        for key in missing:
            try:
                self.capabilities[key] = await self._request("GET", f"/capabilities/{key}")
            except HomeAssistantError as err:
                _LOGGER.debug("No definition for capability %s: %s", key, err)
                self.capabilities[key] = None
        if missing:
            await self._cap_store.async_save(self.capabilities)

    # --- status ------------------------------------------------------------------------------

    async def _async_update_data(self) -> dict[str, dict]:
        previous = self.data or {}
        try:
            if not self.all_devices:
                await self.async_discover()
            elif self._listed_at is None or dt_util.utcnow() - self._listed_at >= DEVICE_CHECK:
                try:
                    await self._async_check_devices()
                except HomeAssistantError as err:  # never let the check break the status
                    self._listed_at = dt_util.utcnow()
                    _LOGGER.debug("New-device check failed: %s", err)
            live = official_status(self.hass)
            if live:
                if not self.live:
                    _LOGGER.info("Using the SmartThings integration's live status: no status polling")
                self.live = True
                self.update_interval = LIVE
                # a device the official integration lacks right now keeps its last status
                return {dev_id: live.get(dev_id, previous.get(dev_id)) for dev_id in self.all_devices
                        if dev_id in live or dev_id in previous}
            self.live = False
            self.update_interval = POLL
            out, failed = {}, []
            for dev_id in self.all_devices:
                try:
                    comps = (await self._request("GET", f"/devices/{dev_id}/status")).get("components", {})
                    out[dev_id] = _drop_disabled(comps)
                except HomeAssistantError as err:
                    # offline (the washer is, when its power is off): keep its last status, don't fail the rest
                    failed.append(err)
                    if dev_id in previous:
                        out[dev_id] = previous[dev_id]
            if failed and len(failed) == len(self.all_devices):
                raise failed[0]
            return out
        except HomeAssistantError as err:
            raise UpdateFailed(str(err)) from err

    # --- reading -----------------------------------------------------------------------------

    def device_id(self, kind_or_id: str) -> str:
        return self.devices[kind_or_id]["id"] if kind_or_id in self.devices else kind_or_id

    def value(self, kind: str, cap: str, attr: str, component: str = "main") -> Any:
        comp = (self.data or {}).get(self.device_id(kind), {}).get(component, {})
        return (comp.get(cap, {}).get(attr) or {}).get("value")

    def has(self, kind: str) -> bool:
        return self.device_id(kind) in (self.data or {})

    def remote_enabled(self, kind: str) -> bool:
        v = self.value(kind, "remoteControlStatus", "remoteControlEnabled")
        return v is None if kind == "fridge" else str(v).lower() == "true"

    def running(self, kind: str) -> bool:
        """The washer/dryer is in a cycle (run or pause): its settings can't change then."""
        std = self.value(kind, f"{kind}OperatingState", "machineState")  # run / pause / stop
        sam = self.value(kind, f"samsungce.{kind}OperatingState", "operatingState")  # running / paused / ready
        return str(std).lower() in ("run", "pause") or str(sam).lower() in ("running", "paused")

    def fridge_alarms(self) -> list:
        """The fridge's own alarm list (what its panel / the app would flag), from driverState."""
        state = self.value("fridge", "samsungce.driverState", "driverState") or {}
        for res in state.get("device/0", []) if isinstance(state, dict) else []:
            if res.get("href") == "/alarms/vs/0":
                rep = res.get("rep") or {}
                items = rep.get("x.com.samsung.da.items") or rep.get("alarms") or []
                return items if isinstance(items, list) else [items]
        return []

    def resolve(self, device: str) -> tuple[str, str | None]:
        """'washer' / 'dryer' / a label / a deviceId -> (deviceId, kind or None)."""
        key = device.strip().lower()
        for kind, dev in self.devices.items():
            if key in (kind, dev["label"].lower(), dev["id"].lower()):
                return dev["id"], kind
        for dev_id, dev in self.all_devices.items():
            if key in (dev["label"].lower(), dev_id.lower()):
                return dev_id, None
        return device, None

    # --- writing -----------------------------------------------------------------------------

    async def async_command(self, device: str, capability: str, command: str,
                            arguments: list | None = None, component: str = "main",
                            check_remote: bool = True) -> dict:
        if not self.all_devices:
            await self.async_refresh()
        device_id, kind = self.resolve(device)
        label = self.all_devices.get(device_id, {}).get("label", device)
        if not check_remote and kind in ("washer", "dryer") and self.data and self.running(kind):
            raise HomeAssistantError(
                f"The {label} is in a cycle: its settings can only change before Start (or after the cycle ends).")
        if check_remote and kind and self.data and not self.remote_enabled(kind):
            raise HomeAssistantError(
                f"The {label} has remote control off: press Smart Control on the "
                "machine first (Samsung refuses commands without it).")
        body = {"commands": [{"component": component, "capability": capability, "command": command,
                              "arguments": arguments or []}]}
        result = await self._request("POST", f"/devices/{device_id}/commands", body)
        _LOGGER.info("SmartThings command %s.%s%s -> %s on %s", capability, command, arguments or [], result, label)
        await self.async_request_refresh()  # with live status this costs no API call
        return result
