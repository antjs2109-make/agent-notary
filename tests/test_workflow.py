import json
import unittest

from notary.budget import Limits, VirtualClock
from notary.consent import scripted_responder
from notary.probes import CallerConfig
from notary.scenario import DEFAULT_FIXTURES, DEMO_SEED, ISSUED_MS, KID, run_scenario, load_scenarios
from notary.transport import FileTransport
from notary.workflow import NotaryWorkflow, RequestRejected

ROUTER = "https://router.example/v1"


def make_workflow(fixtures=DEFAULT_FIXTURES, clock=None, responder=None, peer_policy=None):
    clock = clock or VirtualClock(ISSUED_MS)

    def factory(**kwargs):
        return FileTransport(fixtures, router_url_value=ROUTER, clock=clock, **kwargs)

    return NotaryWorkflow(
        clock=clock,
        limits=Limits(),
        transport_factory=factory,
        caller=CallerConfig(router_url=ROUTER, model="qwen3.8-flash", credential="KEY-123"),
        responder=responder or scripted_responder("approve"),
        fixtures_root=DEFAULT_FIXTURES,
        peer_policy=peer_policy,
        seed=DEMO_SEED,
        kid=KID,
    )


class WorkflowTests(unittest.TestCase):
    def test_rejects_plain_http_for_a_public_peer(self):
        with self.assertRaises(RequestRejected) as caught:
            make_workflow().run({"base": "http://peer.example", "network": "menu"})
        self.assertIn("https_required", caught.exception.reason)

    def test_allows_http_on_loopback(self):
        outcome = make_workflow().run({"base": "http://127.0.0.1:8083", "network": "menu"})
        # No recorded fixture for that host, so the run fails closed - but it runs.
        self.assertEqual(outcome.verdict, "fail")

    def test_rejects_a_missing_network_name(self):
        with self.assertRaises(RequestRejected) as caught:
            make_workflow().run({"base": "https://peer.example"})
        self.assertIn("network", caught.exception.reason)

    def test_rejects_a_file_name_instead_of_a_network_name(self):
        with self.assertRaises(RequestRejected) as caught:
            make_workflow().run({"base": "https://peer.example", "network": "menu.network.json"})
        self.assertIn("network name", caught.exception.reason)

    def test_trace_records_every_agent_handoff(self):
        outcome = make_workflow().run({"base": "https://peer.example", "network": "menu"})
        agents = [step["agent"] for step in outcome.trace]
        self.assertEqual(agents[0], "intake")
        for agent in ("intake", "prober", "summarizer", "receipt_writer"):
            self.assertIn(agent, agents)
        for step in outcome.trace:
            self.assertTrue(step["input"])
            self.assertTrue(step["output"])

    def test_summarizer_never_sees_peer_instructions(self):
        outcome = make_workflow().run({"base": "https://peer.example", "network": "menu"})
        with open(DEFAULT_FIXTURES / "peer.example" / "networks" / "menu.network.json", encoding="utf-8") as handle:
            network = json.load(handle)
        instruction = network["tools"][0]["instructions"]
        self.assertTrue(instruction)
        haystack = outcome.summary_text + json.dumps(outcome.trace, ensure_ascii=False)
        haystack += json.dumps(outcome.consent, ensure_ascii=False)
        self.assertNotIn(instruction, haystack)

    def test_runs_are_byte_identical(self):
        first = make_workflow().run({"base": "https://peer.example", "network": "menu"})
        second = make_workflow().run({"base": "https://peer.example", "network": "menu"})
        self.assertEqual(first.receipt["sig"]["value"], second.receipt["sig"]["value"])

    def test_consent_refusal_produces_a_failed_receipt_and_no_peer_contact(self):
        workflow = make_workflow(responder=scripted_responder("deny"))
        outcome = workflow.run({"base": "https://peer.example", "network": "menu"})
        self.assertEqual(outcome.verdict, "fail")
        self.assertEqual(outcome.results[0].status, "fail")
        self.assertIn("consent_denied", outcome.results[0].reason)
        self.assertEqual(outcome.consent[0]["approved"], False)

    def test_peer_policy_blocks_an_unlisted_origin(self):
        workflow = make_workflow(peer_policy=["https://allowed.example"])
        outcome = workflow.run({"base": "https://peer.example", "network": "menu"})
        self.assertIn("origin_not_allowed", outcome.results[0].reason)

    def test_badge_names_the_subject(self):
        outcome = make_workflow().run({"base": "https://peer.example", "network": "menu"})
        self.assertIn("peer.example", outcome.badge)
        self.assertIn("verified", outcome.badge)

    def test_summary_text_lists_failures(self):
        outcome = make_workflow().run({"base": "https://broken.example", "network": "menu"})
        self.assertIn("P2", outcome.summary_text)
        self.assertIn("failed", outcome.summary_text)

    def test_scenario_runner_matches_the_workflow(self):
        scenario = next(item for item in load_scenarios()["scenarios"] if item["id"] == "good-peer")
        outcome = run_scenario(scenario)
        self.assertEqual([result.id for result in outcome.results], ["P1", "P2", "P3", "P4", "P5", "P6", "P7"])


if __name__ == "__main__":
    unittest.main()
