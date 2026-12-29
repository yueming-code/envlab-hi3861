"""Local-only FastAPI test bench for envlab host-side development."""

from __future__ import annotations

import asyncio
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .collector import build_acceptance
from .serial_source import SerialWorker
from .simulator import SCENARIOS, SimulatedDevice
from .store import TelemetryStore

STATIC_DIR = Path(__file__).resolve().parent / "static"
SCENARIO_LABELS = {
    "normal": "正常数据",
    "alarm": "阈值告警",
    "fault": "传感器故障",
    "demo": "循环演示",
}


class SimController:
    """Owns the simulator and keeps a scenario reset atomic with store.reset()."""

    def __init__(self, store: TelemetryStore, scenario: str, seed: int = 42) -> None:
        self.store = store
        self.seed = seed
        self._lock = threading.Lock()
        self.scenario = scenario
        self._device = SimulatedDevice(scenario=scenario, seed=seed)

    def tick(self) -> None:
        with self._lock:
            self.store.ingest_frame(self._device.next_frame())

    def switch(self, scenario: str) -> None:
        with self._lock:
            self.scenario = scenario
            self._device = SimulatedDevice(scenario=scenario, seed=self.seed)
            self.store.reset()


class ScenarioRequest(BaseModel):
    scenario: str


async def _feed_sim(controller: SimController, interval_seconds: float) -> None:
    while True:
        controller.tick()
        await asyncio.sleep(interval_seconds)


def create_app(
    source: str = "sim",
    scenario: str = "demo",
    interval_seconds: float = 0.75,
    serial_port: str | None = None,
    baud: int = 115200,
    seed: int = 42,
) -> FastAPI:
    if source not in ("sim", "serial"):
        raise ValueError("source must be 'sim' or 'serial'")
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario: {scenario}")
    if source == "serial" and not serial_port:
        raise ValueError("serial source requires serial_port")

    store = TelemetryStore()
    controller = SimController(store, scenario, seed=seed) if source == "sim" else None
    link_state: dict[str, Any] = {"connected": False, "message": "等待串口数据", "port": serial_port}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        task: asyncio.Task[None] | None = None
        worker: SerialWorker | None = None
        if controller is not None:
            task = asyncio.create_task(_feed_sim(controller, interval_seconds))
        else:
            def on_state(connected: bool, message: str) -> None:
                link_state["connected"] = connected
                link_state["message"] = message
                link_state["updated_at"] = time.time()

            worker = SerialWorker(store, str(serial_port), baud=baud, on_state=on_state)
            worker.start()
        try:
            yield
        finally:
            if task is not None:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
            if worker is not None:
                worker.stop()
                worker.join(timeout=1.5)

    app = FastAPI(title="envlab host bench", lifespan=lifespan)
    app.state.store = store
    app.state.controller = controller
    app.state.source = source
    app.state.link_state = link_state

    if STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    def payload() -> dict[str, Any]:
        data = store.snapshot(recent_limit=120)
        if controller is not None:
            data["source"] = {
                "mode": "simulation",
                "simulated": True,
                "scenario": controller.scenario,
                "scenario_label": SCENARIO_LABELS[controller.scenario],
                "scenarios": [
                    {"id": key, "label": SCENARIO_LABELS[key]} for key in SCENARIOS
                ],
            }
        else:
            data["source"] = {
                "mode": "serial",
                "simulated": bool(data["latest"] and data["latest"]["sim"]),
                "scenario": None,
                "scenarios": [],
                "serial": {
                    "port": serial_port,
                    "baud": baud,
                    "connected": bool(link_state["connected"]),
                    "message": link_state["message"],
                },
            }
        return data

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/state")
    async def state() -> JSONResponse:
        return JSONResponse(payload())

    @app.post("/api/scenario")
    async def set_scenario(request: ScenarioRequest) -> JSONResponse:
        if controller is None:
            raise HTTPException(status_code=409, detail="串口模式下不能切换模拟场景")
        if request.scenario not in SCENARIOS:
            raise HTTPException(status_code=400, detail=f"未知场景: {request.scenario}")
        controller.switch(request.scenario)
        return JSONResponse(payload())

    @app.post("/api/reset")
    async def reset() -> JSONResponse:
        if controller is None:
            raise HTTPException(status_code=409, detail="串口模式不支持从网页重置计数")
        controller.switch(controller.scenario)
        return JSONResponse(payload())

    @app.get("/api/export.csv")
    async def export_csv() -> Response:
        suffix = "simulation" if controller is not None else "serial"
        headers = {"Content-Disposition": f'attachment; filename="envlab_{suffix}_capture.csv"'}
        return Response(content=store.export_csv(), media_type="text/csv; charset=utf-8", headers=headers)

    @app.get("/api/report")
    async def report() -> JSONResponse:
        data = payload()
        return JSONResponse(
            {
                "generated_at": data["generated_at"],
                "latest": data["latest"],
                "labels": data["labels"],
                "metrics": data["metrics"],
                "acceptance": data["acceptance"],
                "source": data["source"],
                "notice": "主机端采集摘要；模拟数据不是硬件验收结果。",
            }
        )

    return app
