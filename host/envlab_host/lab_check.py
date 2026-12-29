"""Automatic checks for the envlab training lab package.

These checks replay the *saved real captures* and look for the behaviours each
lab is supposed to demonstrate.  They are deliberately separate from
``Collector.build_acceptance``: that checklist asks whether one capture has all
the evidence for a hardware acceptance claim, while a lab is allowed to use a
few separate captures to show one phenomenon.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .collector import Collector
from .protocol import (
    ACTUATOR_FAN,
    ACTUATOR_LAMP,
    ALARM_HUM_HIGH,
    ALARM_LIGHT_LOW,
    FAULT_BH1750,
    FAULT_SHT30,
    Frame,
    expected_actuator_mask,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EVIDENCE_DIR = ROOT / "evidence"


@dataclass(frozen=True)
class LabCheck:
    id: str
    label: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class LabResult:
    id: str
    title: str
    goal: str
    files: tuple[str, ...]
    checks: tuple[LabCheck, ...]
    notes: tuple[str, ...] = ()

    @property
    def passed(self) -> bool:
        return all(check.passed for check in self.checks)

    @property
    def count(self) -> int:
        return len(self.checks)

    @property
    def passed_count(self) -> int:
        return sum(int(check.passed) for check in self.checks)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "goal": self.goal,
            "files": list(self.files),
            "passed": self.passed,
            "passed_count": self.passed_count,
            "count": self.count,
            "checks": [
                {
                    "id": check.id,
                    "label": check.label,
                    "passed": check.passed,
                    "detail": check.detail,
                }
                for check in self.checks
            ],
            "notes": list(self.notes),
        }


@dataclass(frozen=True)
class Capture:
    name: str
    frames: tuple[Frame, ...]
    metrics: dict[str, int | None]


def load_capture(evidence_dir: Path, name: str) -> Capture:
    path = Path(evidence_dir) / name
    collector = Collector()
    frames: list[Frame] = []
    with path.open("r", encoding="utf-8-sig") as handle:
        for line in handle:
            frame = collector.observe_line(line.rstrip("\r\n"))
            if frame is not None:
                frames.append(frame)
    return Capture(name=name, frames=tuple(frames), metrics=collector.to_dict())


def _real_frames(capture: Capture) -> bool:
    metrics = capture.metrics
    return (metrics["real_frames"] or 0) > 0 and (metrics["sim_frames"] or 0) == 0


def _real_detail(capture: Capture) -> str:
    metrics = capture.metrics
    return (
        f"真实 {metrics['real_frames']} 帧 / 模拟 {metrics['sim_frames']} 帧"
    )


def _one_hz(frames: tuple[Frame, ...]) -> tuple[bool, str]:
    deltas = [
        frames[i + 1].uptime_ms - frames[i].uptime_ms for i in range(len(frames) - 1)
    ]
    if not deltas:
        return False, "没有相邻帧"
    count = sum(int(delta == 1000) for delta in deltas)
    return count == len(deltas), f"{count}/{len(deltas)} 个相邻帧间隔 = 1000 ms"


def _all_zero(frames: tuple[Frame, ...], attr: str) -> bool:
    return all((getattr(frame, attr) or 0) == 0 for frame in frames)


def _policy_mismatches(frames: tuple[Frame, ...]) -> list[int]:
    bad: list[int] = []
    for frame in frames:
        expected = expected_actuator_mask(frame.alarm_mask, frame.fault_mask)
        if frame.actuator_mask != expected:
            bad.append(frame.seq)
    return bad


def _policy_detail(bad: list[int], total: int) -> str:
    if not bad:
        return f"逐帧 actuator_mask 与策略一致（{total} 帧）"
    return f"不一致 seq: {bad[:8]}（共 {len(bad)} 帧）"


def _frame_tag(frame: Frame, *, light: bool = False, hum: bool = False) -> str:
    parts = [f"seq{frame.seq}"]
    if light and frame.light_lux is not None:
        parts.append(f"光照 {frame.light_lux} lx")
    if hum and frame.hum_rhx100 is not None:
        parts.append(f"湿度 {frame.hum_rhx100 / 100:.2f}%")
    parts.append(f"alarm={frame.alarm_mask}")
    parts.append(f"actuator={frame.actuator_mask}")
    return " / ".join(parts)


def check_lab1(evidence_dir: Path) -> LabResult:
    cap = load_capture(evidence_dir, "postboard-envlab-baseline-32s.jsonl")
    m = cap.metrics
    clean_zero = all(
        (m[key] or 0) == 0
        for key in ("parse_errors", "noise_lines", "missing_frames", "out_of_order")
    )
    cadence_ok, cadence_detail = _one_hz(cap.frames)
    quiet = (
        _all_zero(cap.frames, "fault_mask")
        and _all_zero(cap.frames, "alarm_mask")
        and _all_zero(cap.frames, "actuator_mask")
    )
    bad = _policy_mismatches(cap.frames)
    return LabResult(
        id="lab1",
        title="实验 1：上电基线与 1Hz 串口协议",
        goal="确认板子 1Hz 出帧、协议字段可用、基线没有告警/故障/误输出。",
        files=(cap.name,),
        checks=(
            LabCheck(
                "frames",
                "有效帧 ≥ 30 且来自真实板端",
                (m["frames_total"] or 0) >= 30 and _real_frames(cap),
                f"{m['frames_total']} 帧；{_real_detail(cap)}",
            ),
            LabCheck(
                "clean",
                "协议错误、噪声行、缺帧、乱序均为 0",
                clean_zero,
                "parse_errors={parse_errors}, noise_lines={noise_lines}, "
                "missing_frames={missing_frames}, out_of_order={out_of_order}".format(**m),
            ),
            LabCheck("cadence", "相邻帧 uptime 间隔均为 1000 ms", cadence_ok, cadence_detail),
            LabCheck(
                "quiet",
                "基线无告警、无故障、无执行器输出",
                quiet,
                "alarm_mask / fault_mask / actuator_mask 全部为 0",
            ),
            LabCheck("policy", "逐帧输出策略一致", not bad, _policy_detail(bad, len(cap.frames))),
        ),
        notes=("32 帧为同一次连续抓取，不是拼接数据。",),
    )


def check_lab2(evidence_dir: Path) -> LabResult:
    cap = load_capture(evidence_dir, "postboard-action-log.jsonl")
    frames = cap.frames
    m = cap.metrics

    trigger_idx = next(
        (
            i
            for i, f in enumerate(frames)
            if f.light_lux is not None
            and f.light_lux < 100
            and f.alarm_mask & ALARM_LIGHT_LOW
            and (f.actuator_mask or 0) & ACTUATOR_LAMP
        ),
        None,
    )
    trigger = frames[trigger_idx] if trigger_idx is not None else None
    clear = None
    if trigger_idx is not None:
        clear = next(
            (
                f
                for f in frames[trigger_idx + 1 :]
                if f.light_lux is not None
                and f.light_lux >= 120
                and not (f.alarm_mask & ALARM_LIGHT_LOW)
                and not ((f.actuator_mask or 0) & ACTUATOR_LAMP)
            ),
            None,
        )
    bad = _policy_mismatches(frames)
    return LabResult(
        id="lab2",
        title="实验 2：低光告警与补光灯",
        goal="遮住 Light Sensor，观察光照低于 100 lx 的进入条件与补光灯联动。",
        files=(cap.name,),
        checks=(
            LabCheck(
                "source",
                "动作段来自真实板端且无协议错误",
                _real_frames(cap) and (m["parse_errors"] or 0) == 0,
                f"{_real_detail(cap)}；parse_errors={m['parse_errors']}",
            ),
            LabCheck(
                "trigger",
                "抓到了遮光后 light<100 lx 且低光告警置位",
                trigger is not None,
                _frame_tag(trigger, light=True) if trigger else "没有 light<100 & alarm bit2 的帧",
            ),
            LabCheck(
                "lamp",
                "低光告警帧同时请求补光灯",
                bool(trigger and (trigger.actuator_mask or 0) & ACTUATOR_LAMP),
                f"actuator=2 在 { _frame_tag(trigger, light=True) if trigger else '未找到' }",
            ),
            LabCheck(
                "clear",
                "回光后光照≥120 lx、低光告警位清零且补光灯关",
                clear is not None,
                _frame_tag(clear, light=True) if clear else "未找到回光后的清除帧",
            ),
            LabCheck(
                "fault",
                "动作段没有传感器故障帧",
                (m["fault_frames"] or 0) == 0,
                f"fault_frames={m['fault_frames']}",
            ),
            LabCheck("policy", "逐帧输出策略一致", not bad, _policy_detail(bad, len(frames))),
        ),
        notes=(
            "action-log 含一次 RESET（seq 回绕），因此不对整段要求 out_of_order=0。",
            "遮光时湿度也被手指抬高，所以 seq235 后同时出现高湿告警；这不影响低光位的检查。",
        ),
    )


def check_lab3(evidence_dir: Path) -> LabResult:
    action = load_capture(evidence_dir, "postboard-action-log.jsonl")
    recovered = load_capture(evidence_dir, "postboard-e53-recovered-raw.txt")
    afterwait = load_capture(evidence_dir, "postboard-e53-recovered-afterwait.txt")
    frames = action.frames

    trigger = next(
        (
            f
            for f in frames
            if f.hum_rhx100 is not None
            and f.hum_rhx100 >= 7000
            and f.alarm_mask & ALARM_HUM_HIGH
            and (f.actuator_mask or 0) & ACTUATOR_FAN
        ),
        None,
    )
    hold = next(
        (
            f
            for f in frames
            if f.hum_rhx100 is not None
            and 6500 <= f.hum_rhx100 < 7000
            and f.alarm_mask & ALARM_HUM_HIGH
            and (f.actuator_mask or 0) & ACTUATOR_FAN
        ),
        None,
    )
    clear = next(
        (
            f
            for f in afterwait.frames
            if f.hum_rhx100 is not None
            and f.hum_rhx100 < 6500
            and not (f.alarm_mask & ALARM_HUM_HIGH)
            and not ((f.actuator_mask or 0) & ACTUATOR_FAN)
        ),
        None,
    )
    all_frames = frames + recovered.frames + afterwait.frames
    all_real = all(_real_frames(c) for c in (action, recovered, afterwait))
    no_parse_errors = all((c.metrics["parse_errors"] or 0) == 0 for c in (action, recovered, afterwait))
    no_faults = all((c.metrics["fault_frames"] or 0) == 0 for c in (action, recovered, afterwait))
    bad = _policy_mismatches(all_frames)
    return LabResult(
        id="lab3",
        title="实验 3：高湿告警、风扇与滞回",
        goal="观察湿度≥70% 触发风扇、在 65%–70% 之间保持、低于 65% 才清除。",
        files=(action.name, recovered.name, afterwait.name),
        checks=(
            LabCheck(
                "source",
                "相关抓包均为真实帧、无协议错误、无传感器故障",
                all_real and no_parse_errors and no_faults,
                f"真实帧总数 {len(all_frames)}；parse_errors=0；fault_frames=0",
            ),
            LabCheck(
                "trigger",
                "抓到了湿度≥70% 且高湿告警置位并开启风扇",
                trigger is not None,
                _frame_tag(trigger, hum=True) if trigger else "未找到湿度≥70% 的触发行",
            ),
            LabCheck(
                "hold",
                "湿度回落到 65%–70% 时仍保持告警并开着风扇",
                hold is not None,
                _frame_tag(hold, hum=True) if hold else "未找到 65%–70% 的保持帧",
            ),
            LabCheck(
                "clear",
                "湿度<65% 的抓包中告警位清零、风扇关闭",
                clear is not None,
                _frame_tag(clear, hum=True) if clear else "未找到湿度<65% 的清除状态",
            ),
            LabCheck("policy", "逐帧输出策略一致", not bad, _policy_detail(bad, len(all_frames))),
        ),
        notes=(
            "高湿触发/保持来自 action-log；<65% 的清除状态来自装回 E53 后同一轮的 after-wait 抓包。",
            "中间未完整录下 65% 临界那一帧；本检查验证的是“触发—保持—清除状态”都实际出现过，不伪造连续性。",
        ),
    )


def check_lab4(evidence_dir: Path) -> LabResult:
    fault = load_capture(evidence_dir, "postboard-no-e53-fault-raw.txt")
    recovered = load_capture(evidence_dir, "postboard-e53-recovered-raw.txt")
    afterwait = load_capture(evidence_dir, "postboard-e53-recovered-afterwait.txt")
    fault_frames = fault.frames
    rec_frames = recovered.frames + afterwait.frames
    fault_mask3 = any(f.fault_mask == 3 for f in fault_frames)
    nulls = bool(fault_frames) and all(
        f.temp_cx100 is None and f.hum_rhx100 is None and f.light_lux is None
        for f in fault_frames
    )
    safe = bool(fault_frames) and all(
        f.alarm_mask == 0 and (f.actuator_mask or 0) == 0 for f in fault_frames
    )
    cadence_ok, cadence_detail = _one_hz(fault_frames)
    recovered_ok = bool(rec_frames) and all(f.fault_mask == 0 for f in rec_frames)
    valid_readings = bool(rec_frames) and all(
        f.temp_cx100 is not None and f.hum_rhx100 is not None and f.light_lux is not None
        for f in rec_frames
    )
    all_frames = fault_frames + rec_frames
    bad = _policy_mismatches(all_frames)
    return LabResult(
        id="lab4",
        title="实验 4：传感器故障保护与装回恢复",
        goal="拔掉 E53，观察 fault_mask、null 读数和输出强制关闭；装回后确认恢复。",
        files=(fault.name, recovered.name, afterwait.name),
        checks=(
            LabCheck(
                "fault_bits",
                "移除 E53 后 fault_mask=3（SHT30 + BH1750 两路故障）",
                fault_mask3,
                f"fault_frames={fault.metrics['fault_frames']}，fault_mask 集合={sorted({f.fault_mask for f in fault_frames})}",
            ),
            LabCheck(
                "nulls",
                "故障帧的三路读数均为 null，不沿用旧值",
                nulls,
                f"temp/hum/light 均为 null（{len(fault_frames)} 帧）",
            ),
            LabCheck(
                "safe",
                "故障期间 alarm_mask=0、actuator_mask=0（风扇/补光灯强制关）",
                safe,
                "全部故障帧 alarm=0 / actuator=0",
            ),
            LabCheck(
                "cadence",
                "故障期间串口仍按 1Hz 出帧",
                cadence_ok,
                cadence_detail,
            ),
            LabCheck(
                "recovered",
                "装回 E53 后 fault_mask 归零",
                recovered_ok,
                f"{len(rec_frames)} 帧故障位全为 0",
            ),
            LabCheck(
                "valid",
                "装回后温湿度、光照读数恢复有效",
                valid_readings,
                f"三路读数非 null（{len(rec_frames)} 帧）",
            ),
            LabCheck("policy", "逐帧输出策略一致", not bad, _policy_detail(bad, len(all_frames))),
        ),
        notes=(
            "这是“整块 E53 取下”的测试：两路同时故障。单路故障注入尚未做，实验报告里要写明。",
            "装回后的抓包仍有湿度滞回状态（alarm=2）；传感器故障位已经归零，不能把滞回误报成故障。",
        ),
    )


CHECKS = {
    "lab1": check_lab1,
    "lab2": check_lab2,
    "lab3": check_lab3,
    "lab4": check_lab4,
}


def run_lab_checks(
    evidence_dir: Path | str = DEFAULT_EVIDENCE_DIR, only: str = "all"
) -> list[LabResult]:
    directory = Path(evidence_dir)
    keys = list(CHECKS) if only == "all" else [only]
    return [CHECKS[key](directory) for key in keys]


def render_report(results: list[LabResult], evidence_dir: Path | str = DEFAULT_EVIDENCE_DIR) -> str:
    passed_labs = sum(int(result.passed) for result in results)
    passed_checks = sum(result.passed_count for result in results)
    total_checks = sum(result.count for result in results)
    stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    lines = [
        "# envlab 实训实验包 · 自动验收报告",
        "",
        f"- 生成时间：{stamp}",
        f"- 证据目录：`{Path(evidence_dir).name}/`",
        f"- 总结果：**{passed_labs}/{len(results)} 个实验通过；{passed_checks}/{total_checks} 项检查通过**",
        "- 说明：这是对真实抓包的回放核对，不是新的板端测试；通过不代表温度≥30℃、单路故障注入等未做的项目也通过。",
        "",
        "| 实验 | 结果 | 检查项 |",
        "|---|---:|---:|",
    ]
    for result in results:
        lines.append(
            f"| [{result.title}](#{result.id}) | {'PASS' if result.passed else 'FAIL'} | "
            f"{result.passed_count}/{result.count} |"
        )
    lines.append("")
    for result in results:
        lines += [
            f'<a id="{result.id}"></a>',
            "",
            f"## {result.title}",
            "",
            f"**目标**：{result.goal}",
            "",
            "**证据文件**：" + "、".join(f"`{name}`" for name in result.files),
            "",
        ]
        for check in result.checks:
            mark = "x" if check.passed else " "
            lines.append(f"- [{mark}] **{check.label}** — {check.detail}")
        if result.notes:
            lines += ["", "**备注**："]
            lines += [f"- {note}" for note in result.notes]
        lines += ["", f"**本实验结论**：{'PASS' if result.passed else 'FAIL'}", ""]
    lines += [
        "## 边界",
        "",
        "- 这 4 个实验只覆盖已做过的真实现象：1Hz 基线、低光补光、高湿/滞回、整块 E53 拔插故障与恢复。",
        "- 未验证：温度≥30℃ 高温路径、单路 CRC/I2C 故障注入、Wi‑Fi/MQTT、小时级稳定性、SPI/NFC/按键。",
        "- 模拟数据（`sim=true`）可用于练习，但不能作为本报告的板端证据。",
        "",
    ]
    return "\n".join(lines)
