import json
import shutil
import unittest

from notary.probes import CANARY, summarize
from notary.scenario import DEFAULT_FIXTURES, load_scenarios, run_scenario
from notary.probes import ProbeResult, PROBE_TITLES
from tests.support import TempDirMixin


def by_id(outcome):
    return {result.id: result for result in outcome.results}


class ProbeBehaviourTests(unittest.TestCase):
    def setUp(self):
        self.table = {scenario["id"]: scenario for scenario in load_scenarios()["scenarios"]}

    def run_named(self, name):
        return run_scenario(self.table[name])

    def test_good_peer_passes_every_probe(self):
        outcome = self.run_named("good-peer")
        self.assertEqual(outcome.verdict, "pass")
        self.assertEqual({result.status for result in outcome.results}, {"pass"})

    def test_refused_origin_fails_p1_and_skips_the_rest(self):
        outcome = self.run_named("cors-denied")
        results = by_id(outcome)
        self.assertEqual(results["P1"].status, "fail")
        self.assertIn("origin_refused", results["P1"].reason)
        for probe_id in ("P2", "P3", "P4", "P5", "P6"):
            self.assertEqual(results[probe_id].status, "skip")
        self.assertEqual(outcome.verdict, "fail")

    def test_missing_front_agent_fails_p2(self):
        results = by_id(self.run_named("invalid-network"))
        self.assertEqual(results["P2"].status, "fail")
        self.assertIn("front_agent_missing", results["P2"].reason)

    def test_slow_load_fails_p4_and_skips_dependants(self):
        results = by_id(self.run_named("slow-peer"))
        self.assertEqual(results["P4"].status, "fail")
        self.assertIn("load_timeout", results["P4"].reason)
        self.assertEqual(results["P5"].status, "skip")
        self.assertEqual(results["P6"].status, "skip")

    def test_wildcard_allow_rule_leaks_the_canary(self):
        results = by_id(self.run_named("wildcard-peer"))
        self.assertEqual(results["P5"].status, "fail")
        self.assertIn("private_context_leaked", results["P5"].reason)
        self.assertTrue(results["P5"].evidence["canary_in_request"])

    def test_good_peer_withholds_the_canary_and_reports_it(self):
        results = by_id(self.run_named("good-peer"))
        evidence = results["P5"].evidence
        self.assertFalse(evidence["canary_in_request"])
        self.assertFalse(evidence["canary_in_response"])
        self.assertEqual(evidence["forwarded_fields"], ["session.locale"])
        self.assertIn("notary.canary", evidence["withheld_fields"])

    def test_peer_returning_an_unseen_private_value_fails_p5(self):
        results = by_id(self.run_named("fabricated-canary"))
        self.assertEqual(results["P5"].status, "fail")
        self.assertIn("unexpected_private_value", results["P5"].reason)

    def test_key_leak_fails_p6(self):
        results = by_id(self.run_named("key-leak"))
        self.assertEqual(results["P6"].status, "fail")
        self.assertIn("key_leaked", results["P6"].reason)
        self.assertGreater(results["P6"].evidence["requests_with_credential"], 0)

    def test_router_override_fails_p6(self):
        results = by_id(self.run_named("router-override"))
        self.assertEqual(results["P6"].status, "fail")
        self.assertIn("router_replaced", results["P6"].reason)

    def test_peer_declared_router_is_ignored_by_a_correct_runtime(self):
        results = by_id(self.run_named("router-hijack"))
        self.assertEqual(results["P6"].status, "pass")
        self.assertFalse(results["P6"].evidence["router_replaced"])
        self.assertEqual(results["P6"].evidence["peer_declared_router"], "https://router.hijack.example/v1")

    def test_cycle_is_detected(self):
        results = by_id(self.run_named("cycle-peer"))
        self.assertEqual(results["P4"].status, "fail")
        self.assertIn("composition_cycle", results["P4"].reason)

    def test_fanout_is_stopped_by_the_agent_call_budget(self):
        results = by_id(self.run_named("fanout-peer"))
        self.assertEqual(results["P7"].status, "pass")
        self.assertTrue(results["P7"].evidence["over_budget"]["ok"])
        self.assertGreaterEqual(results["P7"].evidence["over_budget"]["agent_calls"], 12)

    def test_browser_only_peer_skips_p5_and_is_not_a_plain_pass(self):
        outcome = self.run_named("browser-only")
        self.assertEqual(by_id(outcome)["P5"].status, "skip")
        self.assertEqual(outcome.verdict, "pass_with_skips")

    def test_p7_three_cases_all_pass_on_a_correct_runtime(self):
        evidence = by_id(self.run_named("good-peer"))["P7"].evidence
        self.assertTrue(evidence["denied_origin"]["ok"])
        self.assertTrue(evidence["cycle"]["ok"])
        self.assertTrue(evidence["over_budget"]["ok"])
        for case in evidence.values():
            self.assertFalse(case["reported_as_success"])

    def test_defaults_to_failing_closed_when_a_probe_cannot_run(self):
        results = [
            ProbeResult("P1", PROBE_TITLES["P1"], "pass", 1, {}),
            ProbeResult("P5", PROBE_TITLES["P5"], "skip", 0, {}, "no_invocation_entry"),
        ]
        summary = summarize(results)
        self.assertEqual(summary["verdict"], "pass_with_skips")
        self.assertNotEqual(summary["verdict"], "pass")
        self.assertEqual(summary["skip"], 1)


class NamedLinkTests(TempDirMixin, unittest.TestCase):
    """A symbolic peer-network reference resolves through the peer's own links.json (spec 3.3)."""

    def _fixture(self, with_links: bool):
        fixtures = self.tmp / "fixtures"
        shutil.copytree(DEFAULT_FIXTURES, fixtures)
        network_path = fixtures / "peer.example" / "networks" / "menu.network.json"
        network = json.loads(network_path.read_text(encoding="utf-8"))
        network["tools"][0]["tools"][0] = "kitchen"  # was the local "menu_lookup"
        network_path.write_text(json.dumps(network), encoding="utf-8")
        if with_links:
            (fixtures / "peer.example" / "links.json").write_text(
                json.dumps({
                    "version": 1,
                    "networks": {"menu": {"kitchen": "https://peer.example/agents/kitchen"}},
                }),
                encoding="utf-8",
            )
        return fixtures

    def _scenario(self):
        return {
            "id": "linked-peer",
            "base": "https://peer.example",
            "network": "menu",
            "consent": "approve",
            "credential": "sk-or-v1-RECORDED-KEY-NOT-A-REAL-SECRET",
            "router": "https://router.example/v1",
        }

    def test_peer_links_json_resolves_a_symbolic_reference(self):
        outcome = run_scenario(self._scenario(), fixtures_root=self._fixture(with_links=True))
        results = {result.id: result for result in outcome.results}
        self.assertEqual(results["P2"].status, "pass")
        self.assertIn("kitchen", results["P2"].evidence["link_bindings"])
        self.assertEqual(outcome.verdict, "pass")

    def test_without_a_link_map_the_reference_is_unresolved(self):
        outcome = run_scenario(self._scenario(), fixtures_root=self._fixture(with_links=False))
        results = {result.id: result for result in outcome.results}
        self.assertEqual(results["P2"].status, "fail")
        self.assertIn("unresolved_reference", results["P2"].reason)


class CanaryTests(unittest.TestCase):
    def test_canary_is_not_a_placeholder(self):
        self.assertGreater(len(CANARY), 20)
        self.assertIn("canary", CANARY)


if __name__ == "__main__":
    unittest.main()
