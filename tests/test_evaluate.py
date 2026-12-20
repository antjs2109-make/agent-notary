import contextlib
import io
import json
import shutil
import unittest
from pathlib import Path

from notary.cli import main
from notary.evaluate import evaluate_offline, render_report
from tests.support import TempDirMixin

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"


class OfflineEvalTests(unittest.TestCase):
    """The keyless offline evaluation is the 30-second judge path; it must pass."""

    @classmethod
    def setUpClass(cls):
        cls.report = evaluate_offline()

    def test_evaluation_passes_and_every_check_is_ok(self):
        failing = [check for check in self.report["checks"] if not check["ok"]]
        self.assertEqual(failing, [])
        self.assertTrue(self.report["ok"])
        self.assertEqual(self.report["failed"], 0)
        self.assertEqual(self.report["passed"], self.report["total"])
        self.assertGreaterEqual(self.report["total"], 15)

    def test_evaluation_covers_artifacts_replay_receipts_and_orchestration(self):
        ids = [check["id"] for check in self.report["checks"]]
        for expected in ("A1", "A2", "A3", "A4", "A5", "A6", "A7",
                         "B1", "B2", "C1", "C2", "C3", "D1", "D2", "D3", "D4"):
            self.assertIn(expected, ids)
        self.assertEqual(self.report["mode"], "offline-keyless")
        totals = self.report["replay"]
        self.assertEqual(totals["scenarios"], 12)
        self.assertEqual(totals["ok"], 12)
        self.assertEqual(totals["checks"], 84)

    def test_the_evaluation_runs_fast_enough_for_a_30_second_demo(self):
        # The default evaluation replays twice to prove determinism and still fits the 30-second path.
        self.assertLess(self.report["elapsed_ms"], 30_000)

    def test_render_report_names_every_group_and_the_verdict(self):
        text = render_report(self.report)
        self.assertIn("EVALUATION PASS", text)
        for heading in ("A. Published site artifacts", "B. Recorded peers", "C. Signed receipts", "D. Agent orchestration"):
            self.assertIn(heading, text)

    def test_evaluate_cli_exits_zero_and_prints_pass(self):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["evaluate", "--no-recheck"])
        self.assertEqual(code, 0)
        self.assertIn("EVALUATION PASS", buffer.getvalue())

    def test_evaluate_cli_json_is_machine_readable(self):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["evaluate", "--json", "--no-recheck"])
        self.assertEqual(code, 0)
        payload = json.loads(buffer.getvalue())
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["mode"], "offline-keyless")
        self.assertEqual(payload["passed"], payload["total"])
        self.assertGreaterEqual(payload["total"], 15)


class BrokenArtifactTests(TempDirMixin, unittest.TestCase):
    def test_a_broken_manifest_fails_the_evaluation(self):
        site = self.tmp / "site"
        shutil.copytree(SITE, site)
        manifest = json.loads((site / "agent-manifest.json").read_text("utf-8"))
        manifest.pop("networks")
        (site / "agent-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        report = evaluate_offline(site_root=site, replay_again=False)
        self.assertFalse(report["ok"])
        failed = {check["id"] for check in report["checks"] if not check["ok"]}
        self.assertIn("A1", failed)
        self.assertIn("A2", failed)


if __name__ == "__main__":
    unittest.main()
