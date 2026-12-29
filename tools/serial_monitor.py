#!/usr/bin/env python3
"""Append decoded COM port lines to a UTF-8 file for board-side evidence capture."""
from __future__ import annotations
import argparse
import sys
import time
from pathlib import Path

import serial


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="COM11")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seconds", type=float, default=900)
    args = ap.parse_args()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    ser = serial.Serial(args.port, args.baud, timeout=0.5)
    end = time.time() + args.seconds
    n = 0
    with out.open("a", encoding="utf-8", newline="\n") as fh:
        while time.time() < end:
            line = ser.readline()
            if not line:
                continue
            text = line.decode("utf-8", "replace").strip()
            if text:
                fh.write(text + "\n")
                fh.flush()
                n += 1
                if n % 20 == 0:
                    print(f"{n} lines; last={text[:90]}", flush=True)
    ser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
