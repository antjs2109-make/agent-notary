import unittest

from notary.manifest import (
    collect_calls,
    filter_private_context,
    find_cycle,
    flatten_paths,
    invocation_entry,
    join_url,
    normalize_base,
    parse_peer_url,
    resolve_references,
    validate_links,
    validate_manifest,
    validate_network,
)

MANIFEst = {
    "name": "example",
    "spec": "worldwide-agentic-web-mvp/0.3",
    "networks": [
        {"name": "menu", "front_man": "host", "hocon": "networks/menu.network.json"},
        {"name": "orders", "front_man": "order_host", "hocon": "https://cdn.example/orders.json"},
    ],
    "llm": {"router": "https://router.example/v1", "model": "qwen3.8-flash"},
    "peer_policy": {"allow": ["https://delivery.example"]},
}

NETWORK = {
    "metadata": {"description": "menu", "invocation_url": "https://peer.example/invoke.json"},
    "tools": [
        {"name": "host", "function": {"description": "front", "parameters": {"type": "object"}},
         "instructions": "delegate", "tools": ["lookup", {"url": "https://tools.example/mcp", "tools": ["search"]}]},
        {"name": "lookup", "function": {"description": "lookup"}, "instructions": "read", "tools": []},
    ],
}


class ManifestTests(unittest.TestCase):
    def test_good_manifest_has_no_errors(self):
        self.assertEqual(validate_manifest(MANIFEst), [])

    def test_manifest_needs_networks(self):
        self.assertTrue(validate_manifest({"name": "x"}))

    def test_duplicate_network_names_are_rejected(self):
        document = {"name": "x", "networks": [
            {"name": "a", "front_man": "f", "hocon": "a.json"},
            {"name": "a", "front_man": "f", "hocon": "b.json"},
        ]}
        self.assertTrue(any("duplicate" in error for error in validate_manifest(document)))

    def test_network_without_hocon_is_rejected(self):
        document = {"name": "x", "networks": [{"name": "a", "front_man": "f"}]}
        self.assertTrue(any("hocon" in error for error in validate_manifest(document)))

    def test_absolute_router_is_required_when_present(self):
        document = dict(MANIFEst, llm={"router": "router.example"})
        self.assertTrue(validate_manifest(document))

    def test_good_network_has_no_errors(self):
        self.assertEqual(validate_network(NETWORK), [])

    def test_duplicate_agent_names_are_rejected(self):
        document = {"tools": [
            {"name": "a", "function": {"description": "x"}},
            {"name": "a", "function": {"description": "y"}},
        ]}
        self.assertTrue(any("duplicate" in error for error in validate_network(document)))

    def test_reference_must_be_string_or_object(self):
        document = {"tools": [{"name": "a", "function": {"description": "x"}, "tools": [5]}]}
        self.assertTrue(validate_network(document))

    def test_links_must_point_at_absolute_urls(self):
        self.assertTrue(validate_links({"networks": {"a": {"peer": "/relative"}}}))

    def test_references_are_classified(self):
        links = {"networks": {"menu": {"delivery": "https://delivery.example/agents/order"}}}
        document = {"tools": [
            {"name": "host", "function": {"description": "f"}, "tools": ["lookup", "delivery", "https://x.example/mcp"]},
            {"name": "lookup", "function": {"description": "l"}, "tools": []},
        ]}
        kinds = {item["to"]: item["kind"] for item in resolve_references(document, links, "menu")}
        self.assertEqual(kinds["lookup"], "local")
        self.assertEqual(kinds["https://delivery.example/agents/order"], "linked")
        self.assertEqual(kinds["https://x.example/mcp"], "external")

    def test_cycle_detection(self):
        graph = {"a": ["b"], "b": ["a"]}
        self.assertEqual(find_cycle(graph), ["a", "b", "a"])
        self.assertIsNone(find_cycle({"a": ["b"], "b": []}))

    def test_collect_calls_ignores_external_urls(self):
        self.assertEqual(collect_calls(NETWORK), {"host": ["lookup"], "lookup": []})

    def test_invocation_entry_absent(self):
        self.assertIsNone(invocation_entry({"tools": []}))

    def test_invocation_entry_present(self):
        entry = invocation_entry(NETWORK)
        self.assertEqual(entry["url"], "https://peer.example/invoke.json")

    def test_private_context_is_deny_by_default(self):
        sly = {"session": {"locale": "en-GB", "token": "secret"}}
        self.assertEqual(filter_private_context(sly, []), {})

    def test_one_named_field_passes(self):
        sly = {"session": {"locale": "en-GB", "token": "secret"}, "notary": {"canary": "x"}}
        self.assertEqual(filter_private_context(sly, ["session.locale"]), {"session": {"locale": "en-GB"}})

    def test_wildcard_rule_forwards_everything(self):
        sly = {"notary": {"canary": "x"}}
        self.assertEqual(filter_private_context(sly, ["*"]), sly)

    def test_parent_rule_forwards_the_subtree(self):
        sly = {"session": {"locale": "en-GB", "token": "t"}}
        self.assertEqual(filter_private_context(sly, ["session"]), sly)

    def test_flatten_paths(self):
        self.assertEqual(
            flatten_paths({"a": {"b": 1}, "c": [1, 2]}),
            ["a.b", "c"],
        )

    def test_peer_url_split(self):
        self.assertEqual(
            parse_peer_url("https://peer.example/agents/menu"),
            ("https://peer.example/agents", "menu"),
        )
        self.assertEqual(parse_peer_url("https://peer.example/menu"), ("https://peer.example", "menu"))

    def test_base_url_must_be_http_or_https(self):
        with self.assertRaises(ValueError):
            normalize_base("ftp://peer.example")
        self.assertEqual(normalize_base("https://Peer.Example/"), "https://peer.example")

    def test_join_url_keeps_absolute_locations(self):
        self.assertEqual(join_url("https://peer.example/agents", "n.json"), "https://peer.example/agents/n.json")
        self.assertEqual(join_url("https://peer.example/agents", "https://cdn.example/n.json"), "https://cdn.example/n.json")


if __name__ == "__main__":
    unittest.main()
