import json
import unittest
from pathlib import Path

from notary.receipt import verify_receipt
from notary.scenario import ISSUED_MS, report_markdown, replay_all

ROOT = Path(__file__).resolve().parent.parent


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = replay_all()

    def test_every_scenario_matches_its_expectation(self):
        mismatches = [scenario["id"] for scenario in self.report["scenarios"] if not scenario["ok"]]
        self.assertEqual(mismatches, [])

    def test_totals_add_up(self):
        totals = self.report["totals"]
        self.assertEqual(totals["scenarios"], len(self.report["scenarios"]))
        self.assertEqual(totals["scenarios"], totals["ok"] + totals["failed"])
        self.assertEqual(totals["checks"], totals["scenarios"] * 7)
        self.assertEqual(totals["checks"], totals["pass"] + totals["fail"] + totals["skip"])

    def test_every_scenario_declares_all_seven_expectations(self):
        for scenario in self.report["scenarios"]:
            self.assertEqual(len(scenario["expected"]["statuses"]), 7, scenario["id"])

    def test_every_receipt_verifies_against_the_published_key(self):
        keys = self.report["keys"]
        for scenario in self.report["scenarios"]:
            result = verify_receipt(scenario["receipt"], keys, now_ms=ISSUED_MS + 1000)
            self.assertTrue(result["ok"], f"{scenario['id']}: {result['reason']}")

    def test_replay_is_reproducible(self):
        again = replay_all()
        first = [scenario["receipt"]["sig"]["value"] for scenario in self.report["scenarios"]]
        second = [scenario["receipt"]["sig"]["value"] for scenario in again["scenarios"]]
        self.assertEqual(first, second)

    def test_report_markdown_has_a_row_per_scenario(self):
        markdown = report_markdown(self.report)
        for scenario in self.report["scenarios"]:
            self.assertIn(f"| {scenario['id']} |", markdown)
        self.assertIn("A `skip` is never counted as a pass", markdown)

    def test_failing_scenarios_explain_themselves(self):
        failing = [scenario for scenario in self.report["scenarios"] if scenario["actual"]["verdict"] == "fail"]
        self.assertGreater(len(failing), 0)
        for scenario in failing:
            reasons = [check.get("reason", "") for check in scenario["checks"] if check["status"] == "fail"]
            self.assertTrue(all(reasons), scenario["id"])

    def test_artifacts_live_where_the_readme_says(self):
        for name in ("README.md", "fixtures/scenarios.json"):
            self.assertTrue((ROOT / name).exists(), name)


if __name__ == "__main__":
    unittest.main()
