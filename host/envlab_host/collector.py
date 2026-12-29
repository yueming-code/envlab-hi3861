"""Session metrics for captured envlab telemetry."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from .protocol import (
    ACTUATOR_FAN,
    ACTUATOR_LABELS,
    ACTUATOR_LAMP,
    ALARM_HUM_HIGH,
    ALARM_LABELS,
    ALARM_LIGHT_LOW,
    ALARM_TEMP_HIGH,
    FAULT_BH1750,
    FAULT_LABELS,
    FAULT_SHT30,
    Frame,
    NoiseLine,
    ProtocolError,
    label_masks,
    parse_frame,
)


@dataclass
class Collector:
    """Counters and sequence checks; it does not decide hardware acceptance."""

    frames_total: int = 0
    sim_frames: int = 0
    real_frames: int = 0
    parse_errors: int = 0
    noise_lines: int = 0
    missing_frames: int = 0
    out_of_order: int = 0
    fault_frames: int = 0
    alarm_frames: int = 0
    fault_recoveries: int = 0
    fan_on_frames: int = 0
    lamp_on_frames: int = 0
    first_seq: int | None = None
    last_seq: int | None = None
    first_uptime_ms: int | None = None
    last_uptime_ms: int | None = None
    _last_fault_mask: int = field(default=0, repr=False)

    def observe(self, frame: Frame) -> None:
        if self._last_fault_mask & FAULT_SHT30 and not frame.fault_mask & FAULT_SHT30:
            self.fault_recoveries += 1
        if self._last_fault_mask & FAULT_BH1750 and not frame.fault_mask & FAULT_BH1750:
            self.fault_recoveries += 1
        self._last_fault_mask = frame.fault_mask

        self.frames_total += 1
        self.sim_frames += int(frame.sim)
        self.real_frames += int(not frame.sim)
        self.fault_frames += int(bool(frame.fault_mask))
        self.alarm_frames += int(bool(frame.alarm_mask))
        if frame.actuator_mask is not None:
            self.fan_on_frames += int(bool(frame.actuator_mask & ACTUATOR_FAN))
            self.lamp_on_frames += int(bool(frame.actuator_mask & ACTUATOR_LAMP))
        if self.first_seq is None:
            self.first_seq = frame.seq
            self.first_uptime_ms = frame.uptime_ms
        else:
            if frame.seq <= self.last_seq:  # type: ignore[operator]
                self.out_of_order += 1
            else:
                self.missing_frames += frame.seq - self.last_seq - 1  # type: ignore[operator]
        self.last_seq = frame.seq
        self.last_uptime_ms = frame.uptime_ms

    def observe_line(self, line: str) -> Frame | None:
        """Parse and observe one line.  Noise is ignored; bad telemetry is counted."""
        if not line or not line.strip():
            return None
        try:
            frame = parse_frame(line)
        except NoiseLine:
            self.noise_lines += 1
            return None
        except ProtocolError:
            self.parse_errors += 1
            return None
        self.observe(frame)
        return frame

    def to_dict(self) -> dict[str, int | None]:
        return {
            "frames_total": self.frames_total,
            "sim_frames": self.sim_frames,
            "real_frames": self.real_frames,
            "parse_errors": self.parse_errors,
            "noise_lines": self.noise_lines,
            "missing_frames": self.missing_frames,
            "out_of_order": self.out_of_order,
            "fault_frames": self.fault_frames,
            "alarm_frames": self.alarm_frames,
            "fault_recoveries": self.fault_recoveries,
            "fan_on_frames": self.fan_on_frames,
            "lamp_on_frames": self.lamp_on_frames,
            "first_seq": self.first_seq,
            "last_seq": self.last_seq,
            "first_uptime_ms": self.first_uptime_ms,
            "last_uptime_ms": self.last_uptime_ms,
        }


def collect_lines(lines: Iterable[str]) -> Collector:
    collector = Collector()
    for line in lines:
        collector.observe_line(line)
    return collector


def build_acceptance(metrics: dict[str, int | None]) -> dict[str, object]:
    """Return transparent checklist results, never a fake 'hardware passed' badge."""
    frames = metrics["frames_total"] or 0
    real_frames = metrics["real_frames"] or 0
    sim_frames = metrics["sim_frames"] or 0
    checks = [
        {
            "id": "frames",
            "label": "有效帧数 ≥ 30",
            "pass": frames >= 30,
            "detail": f"{frames} 帧",
        },
        {
            "id": "real_source",
            "label": "数据全部来自真实板端（非模拟）",
            "pass": real_frames > 0 and sim_frames == 0,
            "detail": f"真实 {real_frames} 帧 / 模拟 {sim_frames} 帧",
        },
        {
            "id": "protocol_clean",
            "label": "协议错误、缺帧、乱序均为 0",
            "pass": (metrics["parse_errors"] or 0) == 0
            and (metrics["missing_frames"] or 0) == 0
            and (metrics["out_of_order"] or 0) == 0,
            "detail": "parse_errors={parse_errors}, missing={missing_frames}, out_of_order={out_of_order}".format(
                **metrics
            ),
        },
        {
            "id": "alarm_observed",
            "label": "观察到阈值告警帧",
            "pass": (metrics["alarm_frames"] or 0) > 0,
            "detail": f"{metrics['alarm_frames']} 帧",
        },
        {
            "id": "fault_observed",
            "label": "观察到传感器故障帧",
            "pass": (metrics["fault_frames"] or 0) > 0,
            "detail": f"{metrics['fault_frames']} 帧",
        },
        {
            "id": "fault_recovered",
            "label": "观察到故障后恢复",
            "pass": (metrics["fault_recoveries"] or 0) > 0,
            "detail": f"{metrics['fault_recoveries']} 次传感器恢复",
        },
        {
            "id": "actuator_response",
            "label": "观察到告警驱动的风扇与补光灯",
            "pass": (metrics.get("fan_on_frames") or 0) > 0
            and (metrics.get("lamp_on_frames") or 0) > 0,
            "detail": f"风扇 {metrics.get('fan_on_frames') or 0} 帧 / 补光灯 {metrics.get('lamp_on_frames') or 0} 帧",
        },
    ]
    hardware_ready = real_frames > 0 and sim_frames == 0 and all(bool(c["pass"]) for c in checks)
    return {
        "verdict": "HARDWARE_EVIDENCE_COMPLETE" if hardware_ready else (
            "SIMULATION_ONLY" if sim_frames > 0 and real_frames == 0 else "INCOMPLETE"
        ),
        "checks": checks,
        "note": "模拟数据只能验证主机端软件，不能作为板端验收或简历中的实测结果。",
    }


def describe_masks(frame: Frame | None) -> dict[str, list[str]]:
    if frame is None:
        return {"faults": [], "alarms": [], "actuators": []}
    return {
        "faults": label_masks(frame.fault_mask, FAULT_LABELS),
        "alarms": label_masks(frame.alarm_mask, ALARM_LABELS),
        "actuators": label_masks(frame.actuator_mask or 0, ACTUATOR_LABELS),
    }
