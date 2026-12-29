"""envlab.v1 line protocol: parsing, validation and small view helpers.

The wire format is deliberately integer-only.  Hi3861 firmware can format it
without floating point printf support, while the host converts fixed-point
values to human-friendly Celsius / RH numbers for display.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

SCHEMA = "envlab.v1"

FAULT_SHT30 = 0x01
FAULT_BH1750 = 0x02
FAULT_MASK_ALL = FAULT_SHT30 | FAULT_BH1750

ALARM_TEMP_HIGH = 0x01
ALARM_HUM_HIGH = 0x02
ALARM_LIGHT_LOW = 0x04
ALARM_MASK_ALL = ALARM_TEMP_HIGH | ALARM_HUM_HIGH | ALARM_LIGHT_LOW

ACTUATOR_FAN = 0x01
ACTUATOR_LAMP = 0x02
ACTUATOR_MASK_ALL = ACTUATOR_FAN | ACTUATOR_LAMP

TEMP_MIN_CX100 = -4000
TEMP_MAX_CX100 = 12500
HUM_MIN_RHX100 = 0
HUM_MAX_RHX100 = 10000
LIGHT_MIN_LUX = 0
LIGHT_MAX_LUX = 65535

_DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,31}$")


class ProtocolError(ValueError):
    """A line looked like telemetry but violated envlab.v1."""


class NoiseLine(ProtocolError):
    """A serial-log line that contains no JSON object (safe to ignore)."""


@dataclass(frozen=True, slots=True)
class Frame:
    schema: str
    device: str
    seq: int
    uptime_ms: int
    temp_cx100: int | None
    hum_rhx100: int | None
    light_lux: int | None
    fault_mask: int
    alarm_mask: int
    actuator_mask: int | None = None
    sim: bool = False

    @property
    def temperature_c(self) -> float | None:
        return None if self.temp_cx100 is None else self.temp_cx100 / 100.0

    @property
    def humidity_rh(self) -> float | None:
        return None if self.hum_rhx100 is None else self.hum_rhx100 / 100.0

    def as_dict(self) -> dict[str, Any]:
        """Wire dictionary.  The sim marker is only emitted for simulator frames."""
        data: dict[str, Any] = {
            "schema": self.schema,
            "device": self.device,
            "seq": self.seq,
            "uptime_ms": self.uptime_ms,
            "temp_cx100": self.temp_cx100,
            "hum_rhx100": self.hum_rhx100,
            "light_lux": self.light_lux,
            "fault_mask": self.fault_mask,
            "alarm_mask": self.alarm_mask,
        }
        if self.actuator_mask is not None:
            data["actuator_mask"] = self.actuator_mask
        if self.sim:
            data["sim"] = True
        return data

    def to_json(self) -> str:
        return json.dumps(self.as_dict(), ensure_ascii=False, separators=(",", ":"))

    def as_view(self, received_at: str | None = None) -> dict[str, Any]:
        """Readable, JSON-safe view used by the API, UI and CSV export."""
        view: dict[str, Any] = {
            "schema": self.schema,
            "device": self.device,
            "seq": self.seq,
            "uptime_ms": self.uptime_ms,
            "temperature_c": self.temperature_c,
            "humidity_rh": self.humidity_rh,
            "light_lux": self.light_lux,
            "fault_mask": self.fault_mask,
            "alarm_mask": self.alarm_mask,
            "actuator_mask": self.actuator_mask,
            "sim": self.sim,
        }
        if received_at is not None:
            view["received_at"] = received_at
        return view


def _require_uint(obj: dict[str, Any], key: str, maximum: int) -> int:
    if key not in obj:
        raise ProtocolError(f"missing field: {key}")
    value = obj[key]
    # bool is a subclass of int in Python; it is not a valid wire number.
    if type(value) is not int or not 0 <= value <= maximum:
        raise ProtocolError(f"{key}: expected integer in 0..{maximum}")
    return value


def _require_int_or_none(obj: dict[str, Any], key: str) -> int | None:
    if key not in obj:
        raise ProtocolError(f"missing field: {key}")
    value = obj[key]
    if value is None:
        return None
    if type(value) is not int:
        raise ProtocolError(f"{key}: expected integer or null")
    return value


def parse_frame(line: str) -> Frame:
    """Parse one serial line (or JSONL record) into a validated frame.

    Leading firmware log text around a single JSON object is tolerated.  A
    line with no JSON object raises NoiseLine so it can be counted separately
    from malformed telemetry.
    """
    if not isinstance(line, str):
        raise ProtocolError("line must be text")
    text = line.strip()
    start = text.find("{")
    if start < 0:
        raise NoiseLine("not a JSON telemetry line")
    end = text.rfind("}")
    if end < start:
        raise ProtocolError("unterminated JSON object")
    try:
        raw = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ProtocolError(f"invalid JSON: {exc.msg}") from exc
    if not isinstance(raw, dict):
        raise ProtocolError("top-level JSON value must be an object")

    if raw.get("schema") != SCHEMA:
        raise ProtocolError(f"schema must be {SCHEMA!r}")
    device = raw.get("device")
    if not isinstance(device, str) or not _DEVICE_ID_RE.fullmatch(device):
        raise ProtocolError("device: expected 1..31 chars in A-Z a-z 0-9 . _ -")

    seq = _require_uint(raw, "seq", 0xFFFFFFFF)
    uptime_ms = _require_uint(raw, "uptime_ms", 0xFFFFFFFF)
    fault_mask = _require_uint(raw, "fault_mask", FAULT_MASK_ALL)
    alarm_mask = _require_uint(raw, "alarm_mask", ALARM_MASK_ALL)

    temp = _require_int_or_none(raw, "temp_cx100")
    hum = _require_int_or_none(raw, "hum_rhx100")
    light = _require_int_or_none(raw, "light_lux")

    sht_failed = bool(fault_mask & FAULT_SHT30)
    bh_failed = bool(fault_mask & FAULT_BH1750)
    if sht_failed and (temp is not None or hum is not None):
        raise ProtocolError("SHT30 fault requires temp_cx100=null and hum_rhx100=null")
    if not sht_failed and (temp is None or hum is None):
        raise ProtocolError("valid SHT30 fields must not be null when no fault is flagged")
    if bh_failed and light is not None:
        raise ProtocolError("BH1750 fault requires light_lux=null")
    if not bh_failed and light is None:
        raise ProtocolError("light_lux must not be null when no fault is flagged")

    if temp is not None and not TEMP_MIN_CX100 <= temp <= TEMP_MAX_CX100:
        raise ProtocolError("temp_cx100 outside -4000..12500")
    if hum is not None and not HUM_MIN_RHX100 <= hum <= HUM_MAX_RHX100:
        raise ProtocolError("hum_rhx100 outside 0..10000")
    if light is not None and not LIGHT_MIN_LUX <= light <= LIGHT_MAX_LUX:
        raise ProtocolError("light_lux outside 0..65535")

    if sht_failed and alarm_mask & (ALARM_TEMP_HIGH | ALARM_HUM_HIGH):
        raise ProtocolError("cannot raise a temperature/humidity alarm while SHT30 is faulty")
    if bh_failed and alarm_mask & ALARM_LIGHT_LOW:
        raise ProtocolError("cannot raise a light alarm while BH1750 is faulty")

    actuator_mask = None
    if "actuator_mask" in raw:
        actuator_mask = raw["actuator_mask"]
        if type(actuator_mask) is not int or not 0 <= actuator_mask <= ACTUATOR_MASK_ALL:
            raise ProtocolError(f"actuator_mask: expected integer in 0..{ACTUATOR_MASK_ALL}")
        if sht_failed and actuator_mask & ACTUATOR_FAN:
            raise ProtocolError("SHT30 fault requires the fan output off")
        if bh_failed and actuator_mask & ACTUATOR_LAMP:
            raise ProtocolError("BH1750 fault requires the fill-light output off")

    sim = raw.get("sim", False)
    if type(sim) is not bool:
        raise ProtocolError("sim must be a boolean when present")

    return Frame(
        schema=SCHEMA,
        device=device,
        seq=seq,
        uptime_ms=uptime_ms,
        temp_cx100=temp,
        hum_rhx100=hum,
        light_lux=light,
        fault_mask=fault_mask,
        alarm_mask=alarm_mask,
        actuator_mask=actuator_mask,
        sim=sim,
    )


def expected_actuator_mask(alarm_mask: int, fault_mask: int = 0) -> int:
    """Host-side mirror of the board's closed-loop output policy.

    The fan is requested by a temperature or humidity alarm; the fill light is
    requested by a low-light alarm.  Alarm hysteresis is applied before this
    function.  A faulted sensor forces its related outputs off.
    """
    outputs = 0
    if not fault_mask & FAULT_SHT30 and alarm_mask & (ALARM_TEMP_HIGH | ALARM_HUM_HIGH):
        outputs |= ACTUATOR_FAN
    if not fault_mask & FAULT_BH1750 and alarm_mask & ALARM_LIGHT_LOW:
        outputs |= ACTUATOR_LAMP
    return outputs


def label_masks(mask: int, labels: list[tuple[int, str]]) -> list[str]:
    """Return human-readable labels for set bits, in stable declaration order."""
    return [name for bit, name in labels if mask & bit]


FAULT_LABELS = [(FAULT_SHT30, "SHT30 读取失败"), (FAULT_BH1750, "BH1750 读取失败")]
ALARM_LABELS = [
    (ALARM_TEMP_HIGH, "温度偏高"),
    (ALARM_HUM_HIGH, "湿度偏高"),
    (ALARM_LIGHT_LOW, "光照偏低"),
]
ACTUATOR_LABELS = [(ACTUATOR_FAN, "风扇"), (ACTUATOR_LAMP, "补光灯")]
