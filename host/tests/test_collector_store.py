from __future__ import annotations

import json
import unittest

from envlab_host.collector import Collector, build_acceptance, collect_lines
from envlab_host.simulator import SimulatedDevice
from envlab_host.store import TelemetryStore


class CollectorStoreTests(unittest.TestCase):
    def test_sequence_gap_out_of_order_and_masks(self):
        from dataclasses import replace

        c = Collector()
        for seq in (1, 2, 4, 4, 3, 8):
            frame = SimulatedDevice("normal").next_frame()
            c.observe(replace(frame, seq=seq, sim=False))
        s = c.to_dict()
        self.assertEqual(s["frames_total"], 6)
        self.assertEqual(s["real_frames"], 6)
        self.assertEqual(s["first_seq"], 1)
        self.assertEqual(s["last_seq"], 8)
        # seq 1->2 ok; 2->4 gap 1; 4->4 out-of-order; 4->3 out-of-order; 3->8 gap 4
        self.assertEqual(s["out_of_order"], 2)
        self.assertEqual(s["missing_frames"], 5)

    def test_lines_noise_and_parse_errors_are_separate(self):
        good = SimulatedDevice("normal").next_frame().to_json()
        c = Collector()
        self.assertIsNone(c.observe_line("[boot] starting"))
        self.assertIsNone(c.observe_line("not json"))
        self.assertIsNone(c.observe_line('{"schema":"envlab.v1","seq":"bad"}'))
        frame = c.observe_line(good)
        self.assertIsNotNone(frame)
        s = c.to_dict()
        self.assertEqual(s["frames_total"], 1)
        self.assertEqual(s["noise_lines"], 2)
        self.assertEqual(s["parse_errors"], 1)

    def test_simulation_never_gets_hardware_verdict(self):
        device = SimulatedDevice("demo", seed=42)
        frames = [device.next_frame().to_json() for _ in range(80)]
        c = collect_lines(frames)
        self.assertEqual(c.to_dict()["sim_frames"], 80)
        self.assertGreater(c.to_dict()["fan_on_frames"], 0)
        self.assertGreater(c.to_dict()["lamp_on_frames"], 0)
        control_check = next(
            check for check in build_acceptance(c.to_dict())["checks"]
            if check["id"] == "actuator_response"
        )
        self.assertTrue(control_check["pass"])
        self.assertEqual(build_acceptance(c.to_dict())["verdict"], "SIMULATION_ONLY")
        # Even if every other check were true, it must stay simulation-only.
        fake = c.to_dict()
        fake.update(real_frames=80, sim_frames=0)
        self.assertEqual(build_acceptance(fake)["verdict"], "HARDWARE_EVIDENCE_COMPLETE")
        fake["real_frames"] = 0
        fake["sim_frames"] = 80
        self.assertEqual(build_acceptance(fake)["verdict"], "SIMULATION_ONLY")

    def test_store_csv_and_snapshot(self):
        store = TelemetryStore()
        device = SimulatedDevice("normal", seed=42)
        for i in range(3):
            store.ingest_frame(device.next_frame())
        snap = store.snapshot()
        self.assertEqual(snap["status"], "ok")
        self.assertEqual(snap["metrics"]["frames_total"], 3)
        self.assertTrue(snap["latest"]["sim"])
        self.assertEqual(len(snap["timeline"]), 3)
        self.assertEqual(snap["acceptance"]["verdict"], "SIMULATION_ONLY")
        self.assertEqual(snap["latest"]["actuator_mask"], 0)
        csv_text = store.export_csv()
        self.assertTrue(csv_text.startswith("\ufeffreceived_at"))
        self.assertIn("actuator_mask", csv_text.splitlines()[0])
        self.assertEqual(len(csv_text.strip().splitlines()), 4)
        self.assertIn(",1\n", csv_text)

    def test_store_reset_and_no_data(self):
        store = TelemetryStore()
        empty = store.snapshot()
        self.assertEqual(empty["status"], "no_data")
        self.assertIsNone(empty["latest"])
        store.ingest_line("[boot] noise")
        store.ingest_line('{"bad":')
        self.assertEqual(store.metrics()["noise_lines"], 1)
        self.assertEqual(store.metrics()["parse_errors"], 1)
        store.reset()
        self.assertEqual(store.metrics()["frames_total"], 0)
        self.assertIsNone(store.snapshot()["last_parse_error"])


if __name__ == "__main__":
    unittest.main()
