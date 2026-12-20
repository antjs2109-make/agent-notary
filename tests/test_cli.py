import contextlib
import io
import json
import unittest

from notary.cli import main
from tests.support import TempDirMixin


def quiet(argv):
    with contextlib.redirect_stdout(io.StringIO()):
        return main(argv)


class CliTests(TempDirMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.site = self.tmp / "site"
        code = quiet(["replay", "--out", str(self.tmp / "verification"), "--site", str(self.site)])
        self.assertEqual(code, 0)

    def test_replay_writes_reports_and_demo_data(self):
        self.assertTrue((self.tmp / "verification" / "replay-report.json").exists())
        self.assertTrue((self.tmp / "verification" / "replay-report.md").exists())
        demo = json.loads((self.site / "demo" / "replay.json").read_text("utf-8"))
        self.assertEqual(len(demo["scenarios"]), 12)
        self.assertEqual(demo["scenarios"][0]["id"], "good-peer")

    def test_public_keys_are_published_and_the_seed_is_kept_separately(self):
        keys = json.loads((self.site / ".well-known" / "notary-keys.json").read_text("utf-8"))
        self.assertEqual(keys["keys"][0]["alg"], "Ed25519")
        self.assertTrue((self.tmp / "verification" / "keys" / "notary-2027-01.seed").exists())
        self.assertFalse((self.site / "keys").exists())

    def test_receipts_and_badges_are_written_per_scenario(self):
        receipt = json.loads((self.site / "receipts" / "good-peer.json").read_text("utf-8"))
        self.assertEqual(receipt["verdict"], "pass")
        badge = (self.site / "badges" / "good-peer.svg").read_text("utf-8")
        self.assertIn("<svg", badge)
        self.assertIn("verified", badge)

    def test_verify_accepts_a_fresh_receipt(self):
        code = quiet([
            "verify",
            str(self.site / "receipts" / "good-peer.json"),
            "--keys", str(self.site / ".well-known" / "notary-keys.json"),
            "--now", "2027-01-05T13:00:00Z",
        ])
        self.assertEqual(code, 0)

    def test_a_gate_rejects_an_authentic_receipt_that_did_not_pass(self):
        code = quiet([
            "verify",
            str(self.site / "receipts" / "browser-only.json"),
            "--keys", str(self.site / ".well-known" / "notary-keys.json"),
            "--now", "2027-01-05T13:00:00Z",
            "--require-pass",
        ])
        self.assertEqual(code, 1)
        code = quiet([
            "verify",
            str(self.site / "receipts" / "good-peer.json"),
            "--keys", str(self.site / ".well-known" / "notary-keys.json"),
            "--now", "2027-01-05T13:00:00Z",
            "--require-pass",
        ])
        self.assertEqual(code, 0)

    def test_verify_rejects_a_modified_receipt(self):
        path = self.site / "receipts" / "good-peer.json"
        receipt = json.loads(path.read_text("utf-8"))
        receipt["subject"]["base"] = "https://evil.example"
        tampered = self.tmp / "tampered.json"
        tampered.write_text(json.dumps(receipt), encoding="utf-8")
        code = quiet([
            "verify", str(tampered),
            "--keys", str(self.site / ".well-known" / "notary-keys.json"),
        ])
        self.assertEqual(code, 1)

    def test_keygen_writes_an_unpublished_seed(self):
        out = self.tmp / "keys-out"
        self.assertEqual(quiet(["keygen", "--out", str(out), "--kid", "notary-test"]), 0)
        document = json.loads((out / "notary-keys.json").read_text("utf-8"))
        self.assertEqual(document["keys"][0]["kid"], "notary-test")
        seed = out / "keys" / "notary-test.seed"
        self.assertTrue(seed.exists())
        self.assertEqual(oct(seed.stat().st_mode)[-3:], "600")


if __name__ == "__main__":
    unittest.main()
