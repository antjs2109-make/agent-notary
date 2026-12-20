import unittest
from pathlib import Path

from notary.budget import VirtualClock
from notary.transport import FileTransport, TransportError

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "fixtures"


class FileTransportTests(unittest.TestCase):
    def test_serves_a_recorded_response_with_its_latency(self):
        transport = FileTransport(FIXTURES)
        response = transport.request("GET", "https://peer.example/agent-manifest.json")
        self.assertEqual(response.status, 200)
        self.assertEqual(response.content_type, "application/json")
        self.assertEqual(response.json()["name"], "little-oven-pizza")
        self.assertEqual(transport.exchanges[0].ms, 180)

    def test_missing_path_is_a_not_found_error(self):
        transport = FileTransport(FIXTURES)
        with self.assertRaises(TransportError) as caught:
            transport.request("GET", "https://peer.example/nothing.json")
        self.assertEqual(caught.exception.kind, "not_found")
        self.assertEqual(transport.exchanges[0].error, "not_found")

    def test_denied_origin_never_returns_a_response(self):
        transport = FileTransport(FIXTURES, deny_origins=["https://cors.example"])
        with self.assertRaises(TransportError) as caught:
            transport.request("GET", "https://cors.example/agent-manifest.json")
        self.assertEqual(caught.exception.kind, "origin_refused")
        self.assertEqual(len(transport.exchanges), 1)
        self.assertIsNone(transport.exchanges[0].status)

    def test_credential_only_goes_to_the_router_origin(self):
        router = "https://peer.example/v1"
        transport = FileTransport(FIXTURES, router_url_value=router, credential="KEY-123")
        transport.request("GET", "https://peer.example/agent-manifest.json")
        exchange = transport.exchanges[-1]
        self.assertTrue(exchange.credential_seen)
        self.assertIn("authorization", exchange.request_header_names)

    def test_peer_origin_sees_no_credential(self):
        transport = FileTransport(FIXTURES, router_url_value="https://router.example/v1", credential="KEY-123")
        transport.request("GET", "https://peer.example/agent-manifest.json")
        exchange = transport.exchanges[-1]
        self.assertFalse(exchange.credential_seen)
        self.assertNotIn("authorization", exchange.request_header_names)

    def test_injected_runtime_bug_leaks_the_credential(self):
        transport = FileTransport(
            FIXTURES,
            router_url_value="https://router.example/v1",
            credential="KEY-123",
            inject_credential_into_peer=True,
        )
        transport.request("GET", "https://peer.example/agent-manifest.json")
        self.assertTrue(transport.exchanges[-1].credential_seen)

    def test_recorded_latency_moves_a_virtual_clock(self):
        clock = VirtualClock(1000)
        transport = FileTransport(FIXTURES, clock=clock)
        transport.request("GET", "https://peer.example/agent-manifest.json")
        self.assertEqual(clock.now_ms(), 1180)

    def test_exchange_records_digests_not_bodies(self):
        transport = FileTransport(FIXTURES)
        transport.request("GET", "https://peer.example/agent-manifest.json")
        exchange = transport.exchanges[-1]
        self.assertEqual(len(exchange.response_sha256), 64)
        self.assertNotIn("little-oven-pizza", str(exchange.as_dict()))


if __name__ == "__main__":
    unittest.main()
