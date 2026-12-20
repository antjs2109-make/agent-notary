import unittest

from notary.budget import Budget, BudgetExceeded, Limits, VirtualClock
from notary.consent import (
    ConsentDenied,
    ConsentGate,
    OriginNotAllowed,
    scripted_responder,
)


class BudgetTests(unittest.TestCase):
    def test_remote_calls_are_bounded(self):
        budget = Budget(Limits(remote_calls=2), VirtualClock())
        budget.charge_remote()
        budget.charge_remote()
        with self.assertRaises(BudgetExceeded) as caught:
            budget.charge_remote()
        self.assertEqual(caught.exception.kind, "remote_calls")

    def test_agent_calls_are_bounded(self):
        budget = Budget(Limits(agent_calls=1), VirtualClock())
        budget.charge_agent()
        with self.assertRaises(BudgetExceeded):
            budget.charge_agent()

    def test_depth_is_bounded(self):
        budget = Budget(Limits(depth=2), VirtualClock())
        budget.enter(2)
        with self.assertRaises(BudgetExceeded) as caught:
            budget.enter(3)
        self.assertEqual(caught.exception.kind, "depth")

    def test_elapsed_time_is_bounded(self):
        clock = VirtualClock()
        budget = Budget(Limits(seconds=1), clock)
        clock.advance(2500)
        with self.assertRaises(BudgetExceeded) as caught:
            budget.charge_agent()
        self.assertEqual(caught.exception.kind, "seconds")

    def test_snapshot_reports_limits(self):
        snapshot = Budget(Limits(), VirtualClock()).snapshot()
        self.assertEqual(snapshot["limits"]["agent_calls"], 12)
        self.assertEqual(snapshot["max_depth"], 0)


class ConsentTests(unittest.TestCase):
    def test_first_contact_asks_and_is_remembered(self):
        asked = []
        gate = ConsentGate(responder=lambda request: asked.append(request.origin) or True)
        self.assertEqual(gate.ensure("https://peer.example", "manifest"), "approved")
        self.assertEqual(gate.ensure("https://peer.example", "network"), "remembered")
        self.assertEqual(asked, ["https://peer.example"])
        self.assertEqual(gate.contacted_origins, ["https://peer.example"])

    def test_denial_blocks_later_contacts(self):
        gate = ConsentGate(responder=scripted_responder("deny"))
        with self.assertRaises(ConsentDenied):
            gate.ensure("https://peer.example", "manifest")
        with self.assertRaises(ConsentDenied):
            gate.ensure("https://peer.example", "manifest")
        self.assertEqual(gate.contacted_origins, [])

    def test_origin_outside_the_peer_policy_is_refused(self):
        gate = ConsentGate(responder=scripted_responder("approve"), allow_policy=["https://allowed.example"])
        with self.assertRaises(OriginNotAllowed):
            gate.ensure("https://other.example", "manifest")
        self.assertEqual(gate.decisions, [])

    def test_decisions_are_recorded_for_the_receipt(self):
        gate = ConsentGate(responder=scripted_responder("approve"))
        gate.ensure("https://a.example", "manifest", ["GET /agent-manifest.json"])
        record = gate.as_list()[0]
        self.assertEqual(record["origin"], "https://a.example")
        self.assertTrue(record["approved"])
        self.assertFalse(record["remembered"])

    def test_unknown_scripted_answer_is_rejected(self):
        with self.assertRaises(ValueError):
            scripted_responder("maybe")


if __name__ == "__main__":
    unittest.main()
