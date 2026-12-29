"""Tests for the training-lab automatic acceptance checks."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from envlab_host.lab_check import (
    CHECKS,
    DEFAULT_EVIDENCE_DIR,
    render_report,
    run_lab_checks,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


class LabCheckTests(unittest.TestCase):
    def test_all_labs_pass_on_packaged_real_evidence(self):
        results = run_lab_checks(DEFAULT_EVIDENCE_DIR, only="all")
        self.assertEqual([r.id for r in results], ["lab1", "lab2", "lab3", "lab4"])
        self.assertTrue(all(r.passed for r in results), [r.to_dict() for r in results if not r.passed])
        self.assertEqual(sum(r.passed_count for r in results), 23)

    def test_report_contains_summary_and_all_labs(self):
        results = run_lab_checks(DEFAULT_EVIDENCE_DIR)
        report = render_report(results, DEFAULT_EVIDENCE_DIR)
        self.assertIn("4/4 个实验通过", report)
        self.assertIn("23/23 项检查通过", report)
        for lab_id in CHECKS:
            self.assertIn(f'id="{lab_id}"', report)
        self.assertIn("未验证", report)

    def test_missing_baseline_frame_makes_lab1_fail(self):
        source = DEFAULT_EVIDENCE_DIR / "postboard-envlab-baseline-32s.jsonl"
        lines = source.read_text(encoding="utf-8").splitlines()
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / source.name
            # Remove a frame from the middle: sequence gap + broken cadence.
            target.write_text("\n".join(lines[:10] + lines[11:]) + "\n", encoding="utf-8")
            result = run_lab_checks(Path(tmp), only="lab1")[0]
        self.assertFalse(result.passed)
        failed_ids = {check.id for check in result.checks if not check.passed}
        self.assertIn("clean", failed_ids)
        self.assertIn("cadence", failed_ids)

    def test_missing_fault_evidence_fails_lab4(self):
        source = DEFAULT_EVIDENCE_DIR / "postboard-no-e53-fault-raw.txt"
        lines = source.read_text(encoding="utf-8").splitlines()
        rows = [json.loads(line) for line in lines if line.strip().startswith("{")]
        # Valid normal frames are not fault evidence: the lab must fail.
        for row in rows:
            row.update(
                temp_cx100=1700,
                hum_rhx100=6500,
                light_lux=300,
                fault_mask=0,
                alarm_mask=0,
                actuator_mask=0,
            )
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / source.name).write_text(
                "\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8"
            )
            # lab4 also reads recovery captures; copy those unchanged.
            for name in (
                "postboard-e53-recovered-raw.txt",
                "postboard-e53-recovered-afterwait.txt",
            ):
                shutil.copy2(DEFAULT_EVIDENCE_DIR / name, Path(tmp) / name)
            result = run_lab_checks(Path(tmp), only="lab4")[0]
        self.assertFalse(result.passed)
        failed = {check.id for check in result.checks if not check.passed}
        self.assertIn("fault_bits", failed)
        self.assertIn("nulls", failed)

    def test_only_selection_returns_one_lab(self):
        results = run_lab_checks(DEFAULT_EVIDENCE_DIR, only="lab2")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].id, "lab2")


if __name__ == "__main__":
    unittest.main()
