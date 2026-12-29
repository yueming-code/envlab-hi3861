from __future__ import annotations

import time
import unittest

from fastapi.testclient import TestClient

from envlab_host.web import create_app


class WebTests(unittest.TestCase):
    def test_simulation_api_lifecycle(self):
        app = create_app(source="sim", scenario="normal", interval_seconds=0.03)
        with TestClient(app) as client:
            time.sleep(0.11)
            response = client.get("/api/state")
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["source"]["mode"], "simulation")
            self.assertGreater(data["metrics"]["frames_total"], 0)
            self.assertTrue(data["latest"]["sim"])
            self.assertEqual(data["latest"]["actuator_mask"], 0)
            self.assertEqual(data["status"], "ok")

            response = client.post("/api/scenario", json={"scenario": "fault"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["source"]["scenario"], "fault")
            time.sleep(0.25)
            data = client.get("/api/state").json()
            self.assertGreater(data["metrics"]["frames_total"], 0)
            self.assertTrue(any(f["fault_mask"] for f in data["timeline"]))
            self.assertTrue(all(f["actuator_mask"] is not None for f in data["timeline"]))

            self.assertEqual(client.post("/api/scenario", json={"scenario": "bad"}).status_code, 400)
            csv_response = client.get("/api/export.csv")
            self.assertEqual(csv_response.status_code, 200)
            self.assertIn("received_at,device,seq", csv_response.text)
            self.assertIn(",1\n", csv_response.text)
            report = client.get("/api/report").json()
            self.assertEqual(report["acceptance"]["verdict"], "SIMULATION_ONLY")
            self.assertIn("主机端", report["notice"])

    def test_index_and_assets(self):
        app = create_app(source="sim", scenario="normal", interval_seconds=0.1)
        with TestClient(app) as client:
            self.assertEqual(client.get("/").status_code, 200)
            self.assertIn("ENVLAB", client.get("/").text)
            self.assertEqual(client.get("/static/app.js").status_code, 200)
            self.assertEqual(client.get("/static/style.css").status_code, 200)

    def test_serial_mode_never_fabricates_frames(self):
        app = create_app(source="serial", serial_port="COM_ENVLAB_NOT_FOUND")
        with TestClient(app) as client:
            time.sleep(0.15)
            data = client.get("/api/state").json()
            self.assertEqual(data["source"]["mode"], "serial")
            self.assertFalse(data["source"]["simulated"])
            self.assertEqual(data["metrics"]["frames_total"], 0)
            self.assertEqual(data["status"], "no_data")
            self.assertIsNone(data["latest"])
            self.assertTrue(data["source_error"])
            self.assertFalse(data["source"]["serial"]["connected"])
            csv_response = client.get("/api/export.csv")
            self.assertEqual(csv_response.status_code, 200)
            self.assertEqual(len(csv_response.text.strip().splitlines()), 1)
            self.assertEqual(client.post("/api/scenario", json={"scenario": "fault"}).status_code, 409)


if __name__ == "__main__":
    unittest.main()
