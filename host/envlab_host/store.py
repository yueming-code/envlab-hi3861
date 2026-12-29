"""Thread-safe in-memory telemetry store used by the web bench and CLI."""

from __future__ import annotations

import csv
import io
import threading
import time
from collections import deque
from datetime import datetime
from typing import Any

from .collector import Collector, build_acceptance, describe_masks
from .protocol import Frame, NoiseLine, ProtocolError, parse_frame


def local_iso(timestamp: float | None = None) -> str:
    moment = datetime.fromtimestamp(time.time() if timestamp is None else timestamp).astimezone()
    return moment.isoformat(timespec="milliseconds")


class TelemetryStore:
    def __init__(self, history: int = 3600, stale_after_s: float = 3.0) -> None:
        self._entries: deque[tuple[float, Frame]] = deque(maxlen=history)
        self._collector = Collector()
        self._lock = threading.RLock()
        self._last_parse_error: str | None = None
        self._source_error: str | None = None
        self.stale_after_s = stale_after_s

    def reset(self) -> None:
        with self._lock:
            self._entries.clear()
            self._collector = Collector()
            self._last_parse_error = None

    def set_source_error(self, message: str | None) -> None:
        with self._lock:
            self._source_error = message

    def ingest_frame(self, frame: Frame, received_at: float | None = None) -> None:
        wall = time.time() if received_at is None else received_at
        with self._lock:
            self._collector.observe(frame)
            self._entries.append((wall, frame))
            self._last_parse_error = None

    def ingest_line(self, line: str, received_at: float | None = None) -> Frame | None:
        """Ingest one serial/JSONL line. Returns the frame when valid.

        Noise (boot logs and similar) is counted but ignored; malformed lines
        that look like telemetry are counted as protocol errors and retained
        as a short diagnostic message for the bench UI.
        """
        if not line or not line.strip():
            return None
        try:
            frame = parse_frame(line)
        except NoiseLine:
            with self._lock:
                self._collector.noise_lines += 1
            return None
        except ProtocolError as exc:
            with self._lock:
                self._collector.parse_errors += 1
                self._last_parse_error = str(exc)[:300]
            return None
        self.ingest_frame(frame, received_at=received_at)
        return frame

    def metrics(self) -> dict[str, int | None]:
        with self._lock:
            return self._collector.to_dict()

    def export_csv(self) -> str:
        with self._lock:
            entries = list(self._entries)
        output = io.StringIO()
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(
            [
                "received_at",
                "device",
                "seq",
                "uptime_ms",
                "temperature_c",
                "humidity_rh",
                "light_lux",
                "fault_mask",
                "alarm_mask",
                "actuator_mask",
                "sim",
            ]
        )
        for wall, frame in entries:
            writer.writerow(
                [
                    local_iso(wall),
                    frame.device,
                    frame.seq,
                    frame.uptime_ms,
                    "" if frame.temperature_c is None else f"{frame.temperature_c:.2f}",
                    "" if frame.humidity_rh is None else f"{frame.humidity_rh:.2f}",
                    "" if frame.light_lux is None else frame.light_lux,
                    frame.fault_mask,
                    frame.alarm_mask,
                    "" if frame.actuator_mask is None else frame.actuator_mask,
                    int(frame.sim),
                ]
            )
        return "\ufeff" + output.getvalue()

    def snapshot(self, recent_limit: int = 120) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            entries = list(self._entries)
            metrics = self._collector.to_dict()
            last_parse_error = self._last_parse_error
            source_error = self._source_error

        recent = entries[-recent_limit:]
        timeline = [frame.as_view(local_iso(wall)) for wall, frame in recent]
        latest_frame = entries[-1][1] if entries else None
        latest_view = timeline[-1] if timeline else None
        age_ms: int | None = None
        if entries:
            age_ms = max(0, int((now - entries[-1][0]) * 1000))

        if latest_frame is None:
            status = "no_data"
        elif latest_frame.fault_mask:
            status = "fault"
        elif latest_frame.alarm_mask:
            status = "alarm"
        else:
            status = "ok"

        labels = describe_masks(latest_frame)
        return {
            "generated_at": local_iso(now),
            "status": status,
            "stale": bool(entries and age_ms is not None and age_ms > self.stale_after_s * 1000),
            "latest": latest_view,
            "labels": labels,
            "timeline": timeline,
            "metrics": metrics,
            "acceptance": build_acceptance(metrics),
            "last_parse_error": last_parse_error,
            "source_error": source_error,
        }
