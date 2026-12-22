# Architecture notes

## Why the checks are the product

The specification answers "how does a browser find and run another site's agents". It leaves three questions to the
caller: does this network actually resolve, does it respect the trust boundary, and does it behave when something goes
wrong. Agent Notary answers those three with evidence rather than with a description.

The design rule that everything else follows from: **the receipt reports what a process observed, not what a model
believes**. That is why the probe engine has no model dependency, why the evidence for each probe is a digest of
recorded facts, and why a replay on a different machine produces the same signature.

## Request flow

1. **Intake.** Normalise the base URL, reject anything that is not HTTPS (loopback HTTP is allowed for development),
   validate the network name, and open an execution budget.
2. **Consent.** The first contact with a new origin asks the user, naming the origin, purpose and fields. Approval is
   remembered per origin for the session. Refusal stops the run before any request.
3. **Manifest (P1).** Fetch `agent-manifest.json`, check the HTTP status, content type, structure and network names.
   A failure here is fatal for the rest of the run: without a manifest there is nothing to resolve.
4. **Network (P2).** Follow the exact network name from the manifest. The spec requires an exact match and forbids
   choosing another network, so a miss is a failure, not a fallback. Fetch the declared definition, validate the
   structure, require the front agent to exist, fetch the peer's optional `links.json` (spec 3.3 peer-network link
   map) and resolve every reference as local, named link, absolute URL or unresolved. Caller-supplied bindings
   override publisher defaults; a missing or invalid `links.json` is recorded in the evidence but is not a failure by
   itself — only an unresolved reference is.
5. **Schemas (P3).** Validate every declared input schema. A network that declares no schema is a `skip`: the profile
   says SHOULD, so the notary records the omission without pretending a schema was checked.
6. **Load (P4).** Walk the graph. A cycle fails here; a graph deeper than the depth budget fails; a recorded or
   estimated instantiation time above the load budget fails.
7. **Private context (P5).** Build a `sly_data` object containing a canary that no peer is allowed to receive. Filter
   it with the peer's declared allow rules. Send the filtered object to the peer's declared invocation endpoint, then
   check both the outbound body and the response. Two different failures are reported: a forwarded canary (the allow
   rules are too wide) and a returned canary that was never sent (the peer is echoing something it should not have).
8. **Key isolation (P6).** Read the exchange log. Any request to the peer origin that carried `Authorization` or the
   key material fails the run. Separately, compare the router actually in effect with the caller's router: a peer
   manifest may declare its own router as information, but it must not become the active one.
9. **Fail closed (P7).** Three independent cases — a denied origin, a cyclic composition, an over-budget fan-out —
   each must produce a clear failure and must never be reported as success.
10. **Summary and receipt.** The summarizer receives a redacted view: identifier, status, duration, the notary's own
    reason string and an evidence digest. It never receives peer-written instructions. The receipt writer
    canonicalises and signs.

## Determinism

Every source of non-determinism is injected:

* **Clock** — `VirtualClock` advances only by recorded latencies, so `ms` values, the elapsed budget and every digest
  are stable across machines. `RealClock` is used for live runs.
* **Transport** — `FileTransport` reads `<fixtures>/<host>/<path>` with a sidecar `.meta.json` carrying the recorded
  status, content type and latency. `UrlTransport` does the same job over the network with `urllib`.
* **Key** — the demo key derives from a fixed public string. Ed25519 signatures are deterministic, so two replays of
  the same scenario produce identical receipt bytes.

The test suite asserts this: `test_runs_are_byte_identical` and `test_replay_is_reproducible`.

## Threat model

| Actor | Capability | Mitigation |
| --- | --- | --- |
| Peer publisher | Writes the published network, including instructions and schemas | Instructions stay inside the prober; summarizer sees digests only. Structure is validated before use |
| Peer publisher | Allow-lists every private field | P5 reports the forwarded canary with the rule that caused it |
| Peer publisher | Declares its own router to capture inference | P6 compares the effective router with the caller's; the peer's declaration is informational only |
| Peer publisher | Serves a huge or cyclic graph | Depth, agent-call and load budgets; cycle detection |
| A buggy runtime (ours) | Attaches the visitor's key to peer requests | P6 reads the request log; the `key-leak` scenario proves the probe catches it |
| A slow or hostile origin | Hangs the run | Per-probe and total time budgets; the run fails closed |

What the receipt does **not** claim: that the peer is safe, that its answers are true, or that its publisher is
trustworthy. It claims that these checks were run, on these exact bytes, at this time.

## Adding a probe

1. Add an entry to `PROBE_TITLES` and `_DEPENDENCIES` in `notary/probes.py`.
2. Write a function that takes `ProbeContext` and returns a `ProbeResult` with `status`, `ms`, `evidence` and, unless
   it passed, a reason phrased for a person.
3. Charge the budget for every remote call; never call the transport without a consent check.
4. Register it in `_PROBES`, add a fixture peer that fails it, add the scenario and its expectation, and add a test
   asserting both the pass and the fail path.

The replay report and the receipt pick the new probe up automatically.

## Model path (BYOK chat)

The probes and the receipt stay model-free. Alongside them `site/chat.js` runs the published `notary` front
agent on a model the visitor chooses: the page reads the agent's published instructions and the two registered
site actions (`copy_badge` read, `save_receipt` write) from the same public files, sends them as an
OpenAI-compatible chat completion (or Anthropic Messages) straight from the browser to the provider's origin
with the visitor's own key, runs any tool call as that site action, and returns its result to the model. The
provider list is `site/llm/providers.json` (https only); the key lives in the tab's `sessionStorage` and is
attached only to that origin. The manifest's `llm_router.byok_router` and `actions.effects` carry the same
facts for other runtimes and for the Stage 1 conformance check. The chat cannot run P1-P7 itself: those run
from the check form or the CLI.

## Interoperability

* Canonical JSON is the only serialization rule; `canonical_sha256` is published as an MCP tool so anyone can
  recompute a digest.
* The public key document carries both the raw key and a JWK, so a WebCrypto client needs no extra parsing.
* Receipts are plain JSON with a single signature; a verifier needs Ed25519 and SHA-256, nothing else.

## Known weaknesses

* Ed25519 here is a readable reference implementation: not constant time, not audited. A production signer should use
  libsodium, WebCrypto or `cryptography`. The wire format is identical.
* The browser runtime is deterministic. It validates and instantiates networks, and the BYOK chat runs the front
  agent's instructions on a visitor-supplied model to call the two site actions. Running the seven probes from a
  model turn (a model-driven run of the same network) belongs to a later tool bridge or a reference runtime mount.
* Consent is per origin per session; a reload asks again. That is deliberate for a demo, but a directory might want a
  persisted, inspectable consent list.
