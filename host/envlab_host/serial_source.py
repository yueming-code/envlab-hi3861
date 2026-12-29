"""Serial-port reader for a real BearPi-HM Nano (installed lazily)."""

from __future__ import annotations

import threading
from collections.abc import Callable

from .store import TelemetryStore

StateCallback = Callable[[bool, str], None]


class SerialWorker(threading.Thread):
    """Read lines from a serial port and feed valid telemetry into the store.

    The worker reconnects until stop() is called.  No frames are fabricated
    here: only bytes actually read from the port can enter the store.
    """

    def __init__(
        self,
        store: TelemetryStore,
        port: str,
        baud: int = 115200,
        on_state: StateCallback | None = None,
    ) -> None:
        super().__init__(name=f"envlab-serial-{port}", daemon=True)
        self.store = store
        self.port = port
        self.baud = baud
        self.on_state = on_state or (lambda connected, message: None)
        self._stop_event = threading.Event()
        self._serial = None

    def stop(self) -> None:
        self._stop_event.set()
        try:
            if self._serial is not None:
                self._serial.close()
        except Exception:
            pass

    def run(self) -> None:
        try:
            import serial
        except ImportError as exc:
            self.on_state(False, "缺少 pyserial，请先安装 requirements.txt 中的依赖")
            self.store.set_source_error(str(exc))
            return

        last_error = ""
        while not self._stop_event.is_set():
            try:
                self._serial = serial.Serial(self.port, self.baud, timeout=0.4)
                self.store.set_source_error(None)
                self.on_state(True, f"已连接 {self.port} @ {self.baud}")
                last_error = ""
                while not self._stop_event.is_set():
                    raw = self._serial.readline()
                    if not raw:
                        continue
                    line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                    self.store.ingest_line(line)
            except Exception as exc:  # serial.SerialException, OSError, etc.
                message = str(exc) or exc.__class__.__name__
                self.store.set_source_error(message)
                self.on_state(False, message)
                if message != last_error:
                    last_error = message
                self._stop_event.wait(1.5)
            finally:
                try:
                    if self._serial is not None:
                        self._serial.close()
                except Exception:
                    pass
                self._serial = None
        self.on_state(False, "串口读取已停止")
