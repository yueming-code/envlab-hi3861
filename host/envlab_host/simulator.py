"""Deterministic source of simulated envlab frames for pre-hardware work.

Every frame produced here carries sim=true.  Simulated data must never be
presented as a result from a real development board.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .protocol import (
    ALARM_HUM_HIGH,
    ALARM_LIGHT_LOW,
    ALARM_TEMP_HIGH,
    FAULT_BH1750,
    FAULT_SHT30,
    SCHEMA,
    Frame,
    expected_actuator_mask,
)

SCENARIOS = ("normal", "alarm", "fault", "demo")


@dataclass
class Limits:
    """Hysteresis thresholds, all in fixed-point protocol units."""

    temp_enter: int = 3000   # 30.00 C
    temp_clear: int = 2850   # 28.50 C
    hum_enter: int = 7000    # 70.00 %RH
    hum_clear: int = 6500    # 65.00 %RH
    light_enter: int = 100   # < 100 lux enters light-low alarm
    light_clear: int = 120   # >= 120 lux clears the alarm


class AlarmEvaluator:
    """Small host-side mirror of the hysteresis logic in firmware/core."""

    def __init__(self, limits: Limits | None = None) -> None:
        self.limits = limits or Limits()
        self.bits = 0

    def update(
        self,
        temp_cx100: int | None,
        hum_rhx100: int | None,
        light_lux: int | None,
        fault_mask: int = 0,
    ) -> int:
        lim = self.limits
        if fault_mask & FAULT_SHT30:
            self.bits &= ~(ALARM_TEMP_HIGH | ALARM_HUM_HIGH)
        else:
            if temp_cx100 is not None:
                if self.bits & ALARM_TEMP_HIGH:
                    if temp_cx100 < lim.temp_clear:
                        self.bits &= ~ALARM_TEMP_HIGH
                elif temp_cx100 >= lim.temp_enter:
                    self.bits |= ALARM_TEMP_HIGH
            if hum_rhx100 is not None:
                if self.bits & ALARM_HUM_HIGH:
                    if hum_rhx100 < lim.hum_clear:
                        self.bits &= ~ALARM_HUM_HIGH
                elif hum_rhx100 >= lim.hum_enter:
                    self.bits |= ALARM_HUM_HIGH

        if fault_mask & FAULT_BH1750:
            self.bits &= ~ALARM_LIGHT_LOW
        elif light_lux is not None:
            if self.bits & ALARM_LIGHT_LOW:
                if light_lux >= lim.light_clear:
                    self.bits &= ~ALARM_LIGHT_LOW
            elif light_lux < lim.light_enter:
                self.bits |= ALARM_LIGHT_LOW
        return self.bits


def _normal(tick: int, rng: random.Random) -> tuple[int, int, int, int]:
    """Slowly varying, plausible lab conditions with no alarm or fault."""
    jitter = rng.uniform(-0.12, 0.12)
    temp_c = 24.2 + 0.8 * math.sin(tick / 3.5) + jitter
    hum = 53.0 + 4.0 * math.sin(tick / 5.2 + 0.7) + rng.uniform(-0.3, 0.3)
    lux = 430.0 + 85.0 * math.sin(tick / 4.0 + 0.4) + rng.uniform(-4.0, 4.0)
    return round(temp_c * 100), round(hum * 100), int(lux), 0


def _alarm_cycle(tick: int, rng: random.Random) -> tuple[int, int, int, int]:
    """Normal -> warm/humid/dim ramp -> normal; 24 ticks per cycle."""
    phase = tick % 24
    if phase < 4 or phase >= 15:
        return _normal(tick, rng)
    k = (phase - 4) / 10.0
    temp_cx100 = round(2780 + 340 * k)
    hum_rhx100 = round(6100 + 1100 * k)
    light_lux = int(500 - 450 * k)
    return temp_cx100, hum_rhx100, light_lux, 0


def _fault_cycle(tick: int, rng: random.Random) -> tuple[int, int, int, int]:
    """Normal readings with two short sensor-failure windows; 20 ticks a cycle."""
    phase = tick % 20
    temp, hum, light, _ = _normal(tick, rng)
    if phase in (4, 5, 6):
        # The failed sensor is marked by the fault bit; its readings become null.
        # The other sensor keeps its real simulated readings.
        return temp, hum, light, FAULT_SHT30
    if phase in (11, 12):
        return temp, hum, light, FAULT_BH1750
    return temp, hum, light, 0


def _demo_inputs(tick: int, rng: random.Random) -> tuple[int, int, int, int]:
    """Alarm ramp, recovery, SHT30 fault, recovery, BH1750 fault, recovery."""
    phase = tick % 48
    if phase < 24:
        return _alarm_cycle(phase, rng)
    return _fault_cycle(phase - 24, rng)


class SimulatedDevice:
    """A deterministic envlab frame source with explicit simulation tagging."""

    def __init__(
        self,
        scenario: str = "demo",
        seed: int = 42,
        interval_ms: int = 1000,
        device: str = "sim-bearpi01",
    ) -> None:
        if scenario not in SCENARIOS:
            raise ValueError(f"unknown scenario: {scenario}")
        self.scenario = scenario
        self.interval_ms = interval_ms
        self.device = device
        self._rng = random.Random(seed)
        self._alarms = AlarmEvaluator()
        self._tick = 0

    def _inputs(self, tick: int) -> tuple[int, int, int, int]:
        if self.scenario == "normal":
            return _normal(tick, self._rng)
        if self.scenario == "alarm":
            return _alarm_cycle(tick, self._rng)
        if self.scenario == "fault":
            return _fault_cycle(tick, self._rng)
        return _demo_inputs(tick, self._rng)

    def next_frame(self) -> Frame:
        temp, hum, light, fault = self._inputs(self._tick)
        sht_failed = bool(fault & FAULT_SHT30)
        bh_failed = bool(fault & FAULT_BH1750)
        temp_value = None if sht_failed else temp
        hum_value = None if sht_failed else hum
        light_value = None if bh_failed else light
        alarm = self._alarms.update(temp_value, hum_value, light_value, fault)
        actuator = expected_actuator_mask(alarm, fault)

        seq = self._tick + 1
        uptime_ms = (self._tick * self.interval_ms) & 0xFFFFFFFF
        self._tick += 1
        return Frame(
            schema=SCHEMA,
            device=self.device,
            seq=seq,
            uptime_ms=uptime_ms,
            temp_cx100=temp_value,
            hum_rhx100=hum_value,
            light_lux=light_value,
            fault_mask=fault,
            alarm_mask=alarm,
            actuator_mask=actuator,
            sim=True,
        )
