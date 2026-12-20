import copy
import unittest

from notary.budget import Limits
from notary.probes import PROBE_TITLES, ProbeResult, summarize
from notary.receipt import (
    LIMITATION,
    build_receipt,
    keys_document,
    ms_from_iso,
    receipt_digest,
    sign_receipt,
    verify_receipt,
)
from notary.scenario import DEMO_SEED, ISSUED_MS, KID


def sample_receipt(verdict_status="pass"):
    results = [
        ProbeResult("P1", PROBE_TITLES["P1"], verdict_status, 412, {"url": "https://peer.example/agent-manifest.json"}),
        ProbeResult("P5", PROBE_TITLES["P5"], "skip", 0, {}, "no_invocation_entry"),
    ]
    receipt = build_receipt(
        subject={"base": "https://peer.example", "network": "menu", "manifest_sha256": "a" * 64,
                 "network_sha256": "b" * 64},
        results=results,
        summary=summarize(results),
        limits=Limits(),
        issued_ms=ISSUED_MS,
    )
    return sign_receipt(receipt, DEMO_SEED, KID)


class ReceiptTests(unittest.TestCase):
    def test_receipt_carries_the_limitation_and_a_24_hour_expiry(self):
        receipt = sample_receipt()
        self.assertEqual(receipt["limitation"], LIMITATION)
        self.assertEqual(receipt["issued_at"], "2027-01-05T12:00:00Z")
        self.assertEqual(receipt["expires_at"], "2027-01-06T12:00:00Z")
        self.assertEqual(receipt["verdict"], "pass_with_skips")

    def test_signature_verifies_against_the_published_key(self):
        receipt = sample_receipt()
        keys = keys_document(DEMO_SEED, KID, ISSUED_MS)
        result = verify_receipt(receipt, keys, now_ms=ISSUED_MS + 1000)
        self.assertTrue(result["ok"], result["reason"])
        self.assertFalse(result["expired"])

    def test_tampered_receipt_fails_verification(self):
        receipt = sample_receipt()
        keys = keys_document(DEMO_SEED, KID, ISSUED_MS)
        tampered = copy.deepcopy(receipt)
        tampered["subject"]["base"] = "https://evil.example"
        result = verify_receipt(tampered, keys, now_ms=ISSUED_MS + 1000)
        self.assertFalse(result["ok"])
        self.assertIn("bad_signature", result["reason"])

    def test_expired_receipt_is_reported_as_expired_not_valid(self):
        receipt = sample_receipt()
        keys = keys_document(DEMO_SEED, KID, ISSUED_MS)
        later = ISSUED_MS + 25 * 3600 * 1000
        result = verify_receipt(receipt, keys, now_ms=later)
        self.assertTrue(result["ok"])
        self.assertTrue(result["expired"])
        result = verify_receipt(receipt, keys, now_ms=later, check_expiry=False)
        self.assertFalse(result["expired"])

    def test_unknown_key_id_is_rejected(self):
        receipt = sample_receipt()
        keys = keys_document(DEMO_SEED, "some-other-kid", ISSUED_MS)
        result = verify_receipt(receipt, keys, now_ms=ISSUED_MS)
        self.assertFalse(result["ok"])
        self.assertIn("unknown_key", result["reason"])

    def test_unsigned_receipt_is_rejected(self):
        receipt = sample_receipt()
        unsigned = {key: value for key, value in receipt.items() if key != "sig"}
        result = verify_receipt(unsigned, keys_document(DEMO_SEED, KID, ISSUED_MS), now_ms=ISSUED_MS)
        self.assertFalse(result["ok"])
        self.assertIn("unsigned", result["reason"])

    def test_digest_changes_when_a_field_changes(self):
        first = sample_receipt()
        second = sample_receipt("fail")
        self.assertNotEqual(receipt_digest(first), receipt_digest(second))

    def test_keys_document_exposes_a_jwk(self):
        keys = keys_document(DEMO_SEED, KID, ISSUED_MS)
        key = keys["keys"][0]
        self.assertEqual(key["jwk"]["crv"], "Ed25519")
        self.assertEqual(key["jwk"]["x"], key["public_key"])
        self.assertEqual(ms_from_iso(key["created"]), ISSUED_MS)


if __name__ == "__main__":
    unittest.main()
