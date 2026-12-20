"""Agent Notary — a deterministic conformance notary for agentic websites.

Prototype for the Open Agentic Web Challenge (Cognizant, 2026-11-11 - 2027-01-11).

The package is dependency free: Python 3.11+ standard library only. It contains

  canonical   canonical JSON and SHA-256 helpers (one serialization rule)
  ed25519     RFC 8032 Ed25519, so receipts can be signed and verified offline
  schema      the JSON Schema subset used to validate invocation schemas
  manifest    manifest / network-definition validators for MVP Profile 0.3
  budget      execution limits (depth, agent calls, remote calls, seconds)
  transport   recorded (offline) and live HTTP transports with a request log
  consent     consent gate for every third-party origin contact
  probes      P1-P7 conformance probes
  receipt     signed receipt construction and offline verification
  badge       SVG badge rendering
  workflow    the multi-agent workflow (intake -> prober -> summarizer -> receipt)
  scenario    offline scenario replay used by the demo and the test suite
  cli         command line entry point
"""

__version__ = "0.4.0"
ISSUER = "agent-notary/1.0"
SPEC = "worldwide-agentic-web-mvp/0.3"
