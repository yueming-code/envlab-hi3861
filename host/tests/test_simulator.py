from __future__ import annotations

import unittest

from envlab_host.protocol import (
    ACTUATOR_FAN,
    ACTUATOR_LAMP,
    ALARM_HUM_HIGH,
    ALARM_LIGHT_LOW,
    ALARM_TEMP_HIGH,
    FAULT_BH1750,
    FAULT_SHT30,
    expected_actuator_mask,
)
from envlab_host.simulator import AlarmEvaluator, SimulatedDevice


class SimulatorTests(unittest.TestCase):
    def test_deterministic_and_explicitly_simulated(self):
        a = SimulatedDevice("demo", seed=7)
        b = SimulatedDevice("demo", seed=7)
        frames_a = [a.next_frame() for _ in range(50)]
        frames_b = [b.next_frame() for _ in range(50)]
        self.assertEqual(frames_a, frames_b)
        self.assertTrue(all(frame.sim for frame in frames_a))
        self.assertEqual(frames_a[0].seq, 1)
        self.assertEqual([f.seq for f in frames_a][-1], 50)

    def test_normal_has_no_alarm_or_fault(self):
        device = SimulatedDevice("normal", seed=42)
        frames = [device.next_frame() for _ in range(120)]
        self.assertTrue(all(f.alarm_mask == 0 and f.fault_mask == 0 for f in frames))
        self.assertTrue(all(f.actuator_mask == 0 for f in frames))
        self.assertTrue(all(f.temperature_c is not None for f in frames))

    def test_fault_scenario_nulls_only_the_failed_sensor(self):
        device = SimulatedDevice("fault", seed=42)
        frames = [device.next_frame() for _ in range(20)]
        sht = frames[4:7]
        bh = frames[11:13]
        self.assertTrue(all(f.fault_mask == FAULT_SHT30 for f in sht))
        self.assertTrue(all(f.temp_cx100 is None and f.hum_rhx100 is None for f in sht))
        self.assertTrue(all(f.light_lux is not None for f in sht))
        self.assertTrue(all(100 < f.light_lux < 1000 for f in sht))
        self.assertTrue(all(f.fault_mask == FAULT_BH1750 for f in bh))
        self.assertTrue(all(f.light_lux is None for f in bh))
        self.assertTrue(all(f.temp_cx100 is not None for f in bh))
        self.assertTrue(all(2000 < f.temp_cx100 < 3000 for f in bh))
        self.assertEqual(frames[7].fault_mask, 0)
        self.assertEqual(frames[13].fault_mask, 0)

    def test_hysteresis(self):
        ev = AlarmEvaluator()
        self.assertEqual(ev.update(2999, 5000, 500), 0)
        self.assertEqual(ev.update(3000, 5000, 500), ALARM_TEMP_HIGH)
        self.assertEqual(ev.update(2900, 5000, 500), ALARM_TEMP_HIGH)
        self.assertEqual(ev.update(2849, 5000, 500), 0)

        self.assertEqual(ev.update(2500, 7000, 500), ALARM_HUM_HIGH)
        self.assertEqual(ev.update(2500, 6600, 500), ALARM_HUM_HIGH)
        self.assertEqual(ev.update(2500, 6499, 500), 0)

        self.assertEqual(ev.update(2500, 5000, 99), ALARM_LIGHT_LOW)
        self.assertEqual(ev.update(2500, 5000, 119), ALARM_LIGHT_LOW)
        self.assertEqual(ev.update(2500, 5000, 120), 0)

    def test_fault_clears_only_affected_alarm(self):
        ev = AlarmEvaluator()
        self.assertEqual(ev.update(3100, 7500, 50), 7)
        self.assertEqual(ev.update(None, None, 50, FAULT_SHT30), ALARM_LIGHT_LOW)
        self.assertEqual(ev.update(3100, 7500, None, FAULT_BH1750), ALARM_TEMP_HIGH | ALARM_HUM_HIGH)
        self.assertEqual(ev.update(2400, 5000, 500, 0), 0)

    def test_alarm_scenario_raises_all_and_recovers(self):
        device = SimulatedDevice("alarm", seed=42)
        frames = [device.next_frame() for _ in range(24)]
        seen = 0
        for frame in frames:
            seen |= frame.alarm_mask
        self.assertEqual(seen, ALARM_TEMP_HIGH | ALARM_HUM_HIGH | ALARM_LIGHT_LOW)
        self.assertEqual(frames[-1].alarm_mask, 0)

    def test_demo_exercises_alarm_fault_and_recovery(self):
        device = SimulatedDevice("demo", seed=42)
        frames = [device.next_frame() for _ in range(48)]
        self.assertTrue(any(f.alarm_mask for f in frames))
        self.assertTrue(any(f.fault_mask & FAULT_SHT30 for f in frames))
        self.assertTrue(any(f.fault_mask & FAULT_BH1750 for f in frames))
        self.assertTrue(any(f.fault_mask == 0 for f in frames[30:]))

    def test_actuator_mask_follows_alarm_with_fail_safe_off(self):
        device = SimulatedDevice("demo", seed=42)
        frames = [device.next_frame() for _ in range(120)]
        for frame in frames:
            self.assertEqual(frame.actuator_mask,
                             expected_actuator_mask(frame.alarm_mask, frame.fault_mask))
        seen = 0
        for frame in frames:
            seen |= frame.actuator_mask or 0
        self.assertEqual(seen, ACTUATOR_FAN | ACTUATOR_LAMP)

        fault = SimulatedDevice("fault", seed=42)
        fault_frames = [fault.next_frame() for _ in range(20)]
        for frame in fault_frames:
            self.assertEqual(frame.actuator_mask, expected_actuator_mask(frame.alarm_mask, frame.fault_mask))
        self.assertTrue(all(frame.actuator_mask == 0 for frame in fault_frames[4:7]))


if __name__ == "__main__":
    unittest.main()
