"""Consistency tests for the static site.

The UI cannot be unit tested without a browser, but most of what breaks a static
agent site can be checked here: a network file that the manifest points at but
does not exist, an action the manifest advertises but actions.json omits, a DOM
id the script asks for but the page never defines, or a demo file out of step
with the scenario table.
"""

import json
import re
import unittest
from pathlib import Path

from notary.manifest import validate_manifest, validate_network, validate_links, tool_map

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"


def load(path):
    return json.loads(path.read_text("utf-8"))


class SiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = load(SITE / "agent-manifest.json")
        cls.actions = load(SITE / "actions.json")
        cls.html = (SITE / "index.html").read_text("utf-8")
        cls.app_js = (SITE / "app.js").read_text("utf-8")
        cls.loader_js = (SITE / "runtime" / "loader.js").read_text("utf-8")

    def test_manifest_is_valid(self):
        self.assertEqual(validate_manifest(self.manifest), [])

    def test_every_declared_network_file_exists_and_is_valid(self):
        for network in self.manifest["networks"]:
            path = SITE / network["hocon"]
            self.assertTrue(path.exists(), network["hocon"])
            definition = load(path)
            self.assertEqual(validate_network(definition), [], network["name"])
            self.assertIn(network["front_man"], tool_map(definition), network["name"])

    def test_links_file_is_valid(self):
        self.assertEqual(validate_links(load(SITE / "links.json")), [])

    def test_named_links_resolve_every_symbolic_reference(self):
        from notary.manifest import parse_peer_url, unresolved_references

        links = load(SITE / "links.json")
        for network in self.manifest["networks"]:
            definition = load(SITE / network["hocon"])
            self.assertEqual(unresolved_references(definition, links, network["name"]), [], network["name"])
        bindings = links["networks"]["notary"]
        self.assertIn("prober", bindings)
        _base, target = parse_peer_url(bindings["prober"])
        self.assertIn(target, {network["name"] for network in self.manifest["networks"]})

    def test_the_runtime_reads_links_json_and_accepts_bound_names(self):
        self.assertIn("links.json", self.loader_js)
        self.assertIn("bindings", self.loader_js)
        self.assertIn("Object.prototype.hasOwnProperty.call(bindings, child)", self.loader_js)

    def test_manifest_actions_exist_in_actions_file(self):
        declared = self.manifest["actions"]["agentTools"]
        available = {action["name"] for action in self.actions["actions"]}
        self.assertEqual(set(declared), available)

    def test_site_actions_declare_an_effect_and_a_schema(self):
        for action in self.actions["actions"]:
            self.assertIn(action["effect"], {"read", "write", "irreversible"})
            self.assertEqual(action["input_schema"]["type"], "object")

    def test_every_dom_id_used_by_the_script_exists_in_the_page(self):
        wanted = set(re.findall(r'\$\("([a-z0-9-]+)"\)', self.app_js))
        in_page = set(re.findall(r'id="([a-z0-9-]+)"', self.html))
        created = set(re.findall(r'id: "([a-z0-9-]+)"', self.app_js))
        self.assertTrue(wanted)
        missing = sorted(wanted - in_page - created)
        self.assertEqual(missing, [])

    def test_demo_data_covers_every_scenario(self):
        demo = load(SITE / "demo" / "replay.json")
        scenarios = load(ROOT / "fixtures" / "scenarios.json")["scenarios"]
        self.assertEqual([item["id"] for item in demo["scenarios"]], [item["id"] for item in scenarios])
        for item in demo["scenarios"]:
            for field in ("checks", "receipt", "badge_svg", "summary_text", "trace", "budget"):
                self.assertIn(field, item, item["id"])

    def test_every_demo_receipt_verifies_with_the_published_key(self):
        from notary.receipt import verify_receipt

        keys = load(SITE / ".well-known" / "notary-keys.json")
        for path in sorted((SITE / "receipts").glob("*.json")):
            result = verify_receipt(load(path), keys, check_expiry=False)
            self.assertTrue(result["ok"], f"{path.name}: {result['reason']}")

    def test_the_runtime_resolves_paths_from_the_site_root(self):
        # The loader lives in runtime/, so its base must be one level up.
        self.assertIn('new URL("../", import.meta.url)', self.loader_js)

    def test_the_chat_controls_carry_the_agent_check_marks(self):
        for mark in ("key", "key-save", "input", "send"):
            self.assertIn(f'data-agent-check="{mark}"', self.html)
        chat_js = (SITE / "chat.js").read_text("utf-8")
        for action in ("copy_badge", "save_receipt"):
            self.assertIn(action, chat_js)

    def test_the_manifest_declares_a_byok_router_that_is_in_the_provider_list(self):
        router = self.manifest.get("llm_router") or {}
        byok = router.get("byok_router", "")
        self.assertTrue(byok.startswith("https://"), byok)
        providers = load(SITE / "llm" / "providers.json")["providers"]
        endpoints = {provider["endpoint"] for provider in providers}
        self.assertIn(byok, endpoints)
        labels = [provider["label"] for provider in providers]
        self.assertIn("Otari", labels)
        for provider in providers:
            self.assertTrue(provider["endpoint"].startswith("https://"), provider["id"])
            self.assertIn(provider.get("format"), {"openai", "anthropic"})
            self.assertIsInstance(provider.get("model"), str)

    def test_the_provider_select_lists_every_provider_in_the_registry(self):
        providers = load(SITE / "llm" / "providers.json")["providers"]
        for provider in providers:
            self.assertIn(f'value="{provider["id"]}">{provider["label"]}</option>', self.html)

    def test_the_manifest_effect_labels_match_actions_json(self):
        effects = self.manifest["actions"].get("effects") or {}
        labelled = {name: effect for effect, names in effects.items() for name in names}
        for action in self.actions["actions"]:
            self.assertEqual(labelled.get(action["name"]), action["effect"], action["name"])

    def test_no_provider_endpoint_is_written_in_the_page_scripts(self):
        # BYOK endpoints live in llm/providers.json, so the page loads no external host by itself.
        chat_js = (SITE / "chat.js").read_text("utf-8")
        self.assertNotIn("https://", self.app_js)
        self.assertNotIn("https://", chat_js)

    def test_link_slots_declare_the_named_prober_reference(self):
        network = load(SITE / "networks" / "notary.network.json")
        self.assertIn("prober", network.get("link_slots") or {})

    def test_allowed_peers_lists_every_mcp_server_origin(self):
        from urllib.parse import urlparse

        peers = self.manifest.get("allowed_peers") or []
        network = load(SITE / "networks" / "notary.network.json")
        for tool in network["tools"]:
            for child in tool.get("tools", []):
                if isinstance(child, dict) and child.get("url"):
                    parsed = urlparse(child["url"])
                    self.assertIn(f"{parsed.scheme}://{parsed.netloc}", peers)

    def test_the_chat_keeps_a_saved_key_bound_to_its_provider(self):
        # A key saved for one provider must not be attached to another provider's request.
        chat_js = (SITE / "chat.js").read_text("utf-8")
        self.assertIn("keyProvider", chat_js)
        self.assertIn("state.keyProvider === provider.id", chat_js)

    def test_the_page_loads_the_recorded_runs_and_the_runtime(self):
        self.assertIn('src="app.js"', self.html)
        self.assertIn("demo/replay.json", self.app_js)
        self.assertIn("agent-manifest.json", self.app_js)

    def test_the_receipt_limitation_is_shown_to_the_reader(self):
        self.assertIn("not a security guarantee", self.html)

    def test_demo_data_has_every_field_the_interface_reads(self):
        demo = load(SITE / "demo" / "replay.json")
        for scenario in demo["scenarios"]:
            self.assertIn("note", scenario)
            self.assertIn("actual", scenario)
            self.assertIn("verdict", scenario["actual"])
            self.assertTrue(scenario["subject"]["base"])
            self.assertTrue(scenario["subject"]["network"])
            for key in ("pass", "fail", "skip", "total"):
                self.assertIn(key, scenario["summary"])
            self.assertTrue(scenario["receipt"]["sig"]["value"])
            self.assertIn("issued_at", scenario["receipt"])
            self.assertIn("expires_at", scenario["receipt"])
            self.assertIn("limitation", scenario["receipt"])
            self.assertEqual(len(scenario["checks"]), 7)
            for check in scenario["checks"]:
                for key in ("id", "title", "status", "ms", "evidence"):
                    self.assertIn(key, check)
            for step in scenario["trace"]:
                for key in ("agent", "action", "target"):
                    self.assertIn(key, step)
            for key in ("remote_calls", "agent_calls", "limits", "elapsed_ms"):
                self.assertIn(key, scenario["budget"])
            self.assertIn("<svg", scenario["badge_svg"])
            self.assertTrue(scenario["summary_text"])


if __name__ == "__main__":
    unittest.main()
