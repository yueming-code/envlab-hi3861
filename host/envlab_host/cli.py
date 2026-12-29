"""Command-line entry points: simulate, analyze, serve."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from .simulator import SCENARIOS, SimulatedDevice
from .store import TelemetryStore


def _cmd_simulate(args: argparse.Namespace) -> int:
    if args.count < 1:
        raise SystemExit("--count must be >= 1")
    device = SimulatedDevice(scenario=args.scenario, seed=args.seed)
    out = None
    try:
        if args.out:
            out = Path(args.out).open("w", encoding="utf-8", newline="\n")
        for i in range(args.count):
            frame = device.next_frame()
            line = frame.to_json()
            print(line)
            if out is not None:
                out.write(line + "\n")
            if args.interval > 0 and i + 1 < args.count:
                time.sleep(args.interval)
    finally:
        if out is not None:
            out.close()
    return 0


def _cmd_analyze(args: argparse.Namespace) -> int:
    store = TelemetryStore()
    with Path(args.path).open("r", encoding="utf-8-sig") as handle:
        for line in handle:
            store.ingest_line(line.rstrip("\r\n"))
    snapshot = store.snapshot(recent_limit=0)
    result = {
        "input": str(Path(args.path)),
        "metrics": snapshot["metrics"],
        "acceptance": snapshot["acceptance"],
        "last_parse_error": snapshot["last_parse_error"],
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    m = snapshot["metrics"]
    print(f"文件: {args.path}")
    print(
        f"有效帧: {m['frames_total']}  (真实 {m['real_frames']} / 模拟 {m['sim_frames']})"
    )
    print(
        f"协议错误: {m['parse_errors']}  噪声行: {m['noise_lines']}  "
        f"缺帧: {m['missing_frames']}  乱序/重启: {m['out_of_order']}"
    )
    print(
        f"告警帧: {m['alarm_frames']}  故障帧: {m['fault_frames']}  "
        f"恢复次数: {m['fault_recoveries']}"
    )
    print(f"结论: {snapshot['acceptance']['verdict']}")
    print("清单（仅作证据记录，不是自动认证）:")
    for check in snapshot["acceptance"]["checks"]:
        print(f"  [{'x' if check['pass'] else ' '}] {check['label']} — {check['detail']}")
    print(snapshot["acceptance"]["note"])
    if snapshot["last_parse_error"]:
        print(f"最近协议错误: {snapshot['last_parse_error']}")
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    if args.source == "serial" and not args.serial_port:
        raise SystemExit("--source serial 需要 --serial-port（例如 COM5）")
    try:
        import uvicorn
    except ImportError as exc:
        raise SystemExit("缺少 uvicorn，请先安装 requirements.txt") from exc
    from .web import create_app

    app = create_app(
        source=args.source,
        scenario=args.scenario,
        interval_seconds=args.interval,
        serial_port=args.serial_port,
        baud=args.baud,
    )
    print(f"envlab host bench ({args.source}) → http://{args.host}:{args.port}")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


def _cmd_lab_check(args: argparse.Namespace) -> int:
    from .lab_check import DEFAULT_EVIDENCE_DIR, render_report, run_lab_checks

    evidence_dir = Path(args.evidence_dir) if args.evidence_dir else DEFAULT_EVIDENCE_DIR
    results = run_lab_checks(evidence_dir, only=args.lab)
    report = render_report(results, evidence_dir)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(report, encoding="utf-8", newline="\n")

    if args.json:
        payload = {
            "evidence_dir": str(evidence_dir),
            "passed_labs": sum(int(result.passed) for result in results),
            "total_labs": len(results),
            "results": [result.to_dict() for result in results],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for result in results:
            print(f"[{'PASS' if result.passed else 'FAIL'}] {result.title} ({result.passed_count}/{result.count})")
            for check in result.checks:
                print(f"  [{'x' if check.passed else ' '}] {check.label} — {check.detail}")
            for note in result.notes:
                print(f"  note: {note}")
        passed_labs = sum(int(result.passed) for result in results)
        passed_checks = sum(result.passed_count for result in results)
        total_checks = sum(result.count for result in results)
        print(f"\n总结果: {passed_labs}/{len(results)} 个实验通过；{passed_checks}/{total_checks} 项检查通过")
        if args.out:
            print(f"报告已写入: {args.out}")
    return 0 if all(result.passed for result in results) else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="envlab-host",
        description="envlab OpenHarmony 实验的主机端工具（模拟数据不冒充真实板卡）",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sim = sub.add_parser("simulate", help="输出模拟 envlab.v1 数据帧")
    sim.add_argument("--scenario", choices=SCENARIOS, default="demo")
    sim.add_argument("--count", type=int, default=10)
    sim.add_argument("--interval", type=float, default=0.0, help="逐帧间隔秒数，默认不等待")
    sim.add_argument("--seed", type=int, default=42)
    sim.add_argument("--out", help="同时写入 JSONL 文件")
    sim.set_defaults(func=_cmd_simulate)

    analyze = sub.add_parser("analyze", help="分析导出的 JSONL / 串口日志")
    analyze.add_argument("path")
    analyze.add_argument("--json", action="store_true")
    analyze.set_defaults(func=_cmd_analyze)

    serve = sub.add_parser("serve", help="启动本机调试台（模拟或真实串口）")
    serve.add_argument("--source", choices=("sim", "serial"), default="sim")
    serve.add_argument("--scenario", choices=SCENARIOS, default="demo")
    serve.add_argument("--interval", type=float, default=0.75, help="模拟帧刷新间隔秒数")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765, help="网页端口")
    serve.add_argument("--serial-port", help="真实板卡串口号，例如 COM5")
    serve.add_argument("--baud", type=int, default=115200)
    serve.set_defaults(func=_cmd_serve)

    lab = sub.add_parser("lab-check", help="按实训实验包自动验收真实证据")
    lab.add_argument(
        "--lab",
        choices=("all", "lab1", "lab2", "lab3", "lab4"),
        default="all",
        help="只跑某个实验；默认跑全部",
    )
    lab.add_argument("--evidence-dir", help="证据目录；默认用仓库 evidence/")
    lab.add_argument("--out", help="把 Markdown 验收报告写到指定路径")
    lab.add_argument("--json", action="store_true")
    lab.set_defaults(func=_cmd_lab_check)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
