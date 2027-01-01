# Agent Notary

**Conformance checks and signed receipts for agentic websites.**

The open agentic web defines how an agent site publishes a network and how a browser can load another site's agents.
It does not define how to check them before you call them. A directory can list a peer; nothing tells you whether that
peer's network resolves, whether its tool schemas are valid, whether it will leak the private context you send, or
whether it reports a partial failure as success.

Agent Notary is a conforming agent site that performs that check. Give it a peer's base URL, approve the contact, and
it runs seven bounded probes in the caller's browser, records an evidence digest for each, and issues a short-lived
Ed25519 receipt that anyone can verify offline. Directories can require a receipt before listing, publishers can
self-check before deploying, and a calling agent can gate on `verdict == "pass"`.

This repository is the working prototype: a dependency-free Python probe engine, a static agent site (manifest,
networks, runtime, interface, actions), recorded peers for an offline replay, and a test suite.

**Live site:** https://antjs2109-make.github.io/agent-notary/ · **Source:** https://github.com/antjs2109-make/agent-notary
(official Stage 1 `check_site.mjs` on the live URL: PASS, try 1, 2026-12-28 — `verification/conformance-check-20261228.json`).

---

## Run in 30 seconds (no API key, no network)

```shell
./demo.sh --eval                              # 1) keyless offline evaluation: 16/16 checks, ~7 s (alias: python3 -m notary.cli evaluate)
python3 -m unittest discover -s tests -t .    # 2) full unit + integration suite: 149 tests, ~45–55 s
./demo.sh                                     # 3) full local demo: tests + replay + two origins + live 7/7 + browser page
```

**Test results (2026-12-28, this checkout; deployed at https://antjs2109-make.github.io/agent-notary/):**

| Command | Result |
| --- | --- |
| `./demo.sh --eval` (`python3 -m notary.cli evaluate`) | **16/16 checks PASS** · 12/12 scenarios · 84 probe checks (62 pass / 8 fail / 14 skip) · `EVALUATION PASS` |
| `python3 -m unittest discover -s tests -t .` | **Ran 149 tests … OK** (~42 s, includes the OpenSSL Ed25519 cross-check) |
| official Stage 1 conformance (files + page) — live URL | `node conformance/check_site.mjs https://antjs2109-make.github.io/agent-notary/` → **PASS** on try 1 (8.0 s, no retry), `page.model` info (no key set) — `verification/conformance-check-20261228.json` |
| `python3 -m notary.cli replay` | **OK: 12/12 scenarios matched. 62 pass / 8 fail / 14 skip.** (deployed receipts: `--seed-file verification/keys/notary-2027-02.seed` (local gitignored seed; omit flag to verify with built-in replay) `--kid notary-2027-02`) |
| `python3 -m notary.cli run http://127.0.0.1:8081 --network menu --approve` | **verdict: pass (7 pass / 0 fail / 0 skip)** against the bundled demo peer |
| secret / personal-data scan | 0 secrets · 0 personal data in the repository |

The evaluation is offline by construction: it replays the recorded peers with a virtual clock and verifies the
receipts against the key published inside `site/`. It checks the published artifacts (manifest, networks, named
links, actions, key, runtime, receipts, badges), the twelve recorded peers, the agent orchestration trace and
budget, consent-before-contact, expiry, tamper detection and the caller gate. See `docs/SUBMISSION.md`.

---

## 1. Status: what is real, and what is not yet

| Part | State |
| --- | --- |
| Manifest, two published networks, `links.json`, `actions.json` | Implemented (`site/`) |
| Browser runtime: parse, validate, resolve a named network and named links in `links.json`, enforce limits | Implemented (`site/runtime/loader.js`) |
| Interface: URL entry, consent dialog, live probe progress, receipt, offline verify, badge, history | Implemented (`site/`) |
| Seven probes P1-P7 with evidence and fail-closed semantics | Implemented and tested (`notary/probes.py`) |
| Ed25519 receipt, canonical JSON, published key, offline verification | Implemented and tested (`notary/receipt.py`, `notary/ed25519.py`) |
| Keyless offline evaluation (artifacts, replay, receipts, gate, orchestration) | Implemented (`notary/evaluate.py`, `python3 -m notary.cli evaluate`, `./demo.sh --eval`) |
| MCP baseline tools `canonical_sha256`, `validate_json_schema` | Implemented for local runs in `tools/serve.py`; a deployed host needs a real endpoint |
| Deterministic multi-agent workflow with digests and budget | Implemented (`notary/workflow.py`) |
| BYOK chat: model-driven conversational loop over the published `notary` front agent | Implemented (`site/chat.js`, `site/llm/providers.json`, `llm_router.byok_router`) — OpenAI-compatible + Anthropic Messages; the visitor's key stays in the tab and goes only to the chosen provider's origin |
| Public HTTPS deployment | **Live:** https://antjs2109-make.github.io/agent-notary/ (GitHub Pages, `gh-pages` = `site/`, 2026-12-28); demo video still to record |

The receipt never depends on the model. It reports what the prober observed, which is why the same checks can be
replayed offline byte for byte.

---

## 2. The seven probes

| ID | Probe | Method | Passes when |
| --- | --- | --- | --- |
| P1 | Manifest published | `GET {base}/agent-manifest.json` (CORS), JSON parse, schema check | 200, JSON content type, `name`, `networks[].{name,front_man,hocon}`, no duplicate names |
| P2 | Network resolves | Fetch the declared `hocon` and the peer's optional `links.json`, validate, resolve every reference | Valid definition, front agent exists, no unresolved reference (local, named link, or absolute URL) |
| P3 | Invocation schemas | Validate every declared input schema | Structurally valid JSON Schema; a network with no schema is a `skip`, not a pass |
| P4 | Browser load | Instantiate the graph, walk it, measure against the load budget | No cycle, depth within limit, instantiation within 20 s |
| P5 | Private context | Send one delegated request with a canary in `sly_data` | The canary is absent from the request and the response; forwarded fields are the allow-listed ones |
| P6 | Key and router isolation | Inspect the request log for every peer-origin exchange | No credential and no `Authorization` header reached the peer; the peer's declared router did not replace the caller's |
| P7 | Fail closed | Denied origin, composition cycle, over-budget fan-out | Each case produces a clear failure and is never reported as success |

Statuses are `pass`, `fail` and `skip`. A skipped probe is never counted as a pass, and the receipt's verdict says
`pass_with_skips` when every executed check passed but something could not be checked.

Budget, published in every receipt: depth 3, agent calls 12, remote calls 6, concurrency 2, 60 s total, 20 s load.

---

## 3. Architecture

```
caller (browser)
  │  base URL + network name
  ▼
notary  ──delegate──▶  prober  ──▶  P1 … P7  ──▶  results (status, ms, evidence digest)
  │                       │
  │                       └── peer definitions are untrusted: never forwarded to summarizer
  ▼
summarizer  (statuses and digests only)
  ▼
receipt_writer  (canonical JSON + Ed25519)
  ▼
signed receipt  ──▶  history / badge / another agent's gate
```

* **Two networks.** `notary` is the public entry point a person or another agent calls. `probe-runner` is the
  internal network that executes the checks. The split exists for one reason: peer-written instructions are untrusted
  input (spec §5), so they stay inside the prober and never reach the agent that writes the summary.
* **Consent before contact.** Every new origin triggers a consent request naming the origin, the purpose and the
  fields to be sent. Approval is remembered per origin for the session; a refusal means no request is made at all, and
  the receipt says `consent_denied`.
* **No credential to the peer.** The router key is attached only to requests whose origin is the router. The exchange
  log records header names, a "credential seen" boolean and body digests — never the key itself.
* **Deterministic by construction.** Probes take an injected clock and transport, so an offline replay produces the
  same milliseconds, the same evidence hashes and the same signature on any machine.

### Module map

| Path | What it does |
| --- | --- |
| `notary/canonical.py` | One serialization rule: sorted keys, no whitespace, UTF-8 |
| `notary/ed25519.py` | RFC 8032 Ed25519 in the standard library (affine reference algorithm) |
| `notary/schema.py` | The JSON Schema subset used to validate invocation schemas and tool arguments |
| `notary/manifest.py` | Manifest, network and links validation; reference resolution; cycle detection; `sly_data` filtering |
| `notary/budget.py` | Published limits, counters, virtual clock |
| `notary/transport.py` | Recorded transport (fixtures) and live transport (urllib), with the request log |
| `notary/consent.py` | Per-origin consent gate and peer-policy allow list |
| `notary/probes.py` | P1-P7 and the suite runner |
| `notary/receipt.py` | Receipt construction, signing, offline verification, key document |
| `notary/badge.py` | SVG badge and embed snippet |
| `notary/workflow.py` | The multi-agent workflow, trace, prompt-injection boundary |
| `notary/scenario.py` | Offline scenario replay and the report |
| `notary/evaluate.py` | The keyless offline evaluation: artifacts, replay, receipts, gate, orchestration |
| `notary/cli.py` | `evaluate`, `replay`, `run`, `verify`, `keygen` |
| `site/` | The agent site: manifest, networks, runtime, interface, actions, published key, demo data |
| `site/chat.js` | BYOK chat: runs the `notary` front agent on the visitor's model, calls the two site actions as tools |
| `site/llm/providers.json` | Provider registry (endpoint, model, wire format) for the chat; https-only |
| `peer-demo/` | A second site you can actually call, on its own port |
| `tools/serve.py` | Static server with CORS, the peer invocation endpoint and the two MCP tools |
| `fixtures/` | Twelve recorded peers with recorded latencies and the scenario table |
| `tests/` | The unit test suite |

---

## 4. Quick start

Requirements: Python 3.9 or newer. No packages, no build step, no network.

One command does everything below — tests, replay, both origins, a live 7-probe check and an offline
verify — and leaves the site up for a browser:

```shell
./demo.sh              # --check-only to skip the servers, --no-open to skip the browser
./demo.sh --eval       # 30-second keyless offline evaluation only: 16/16 checks, no servers, no network
```

Or run the steps yourself:

```shell
cd agent-notary   # the repository root

# 0. Keyless offline evaluation: artifacts, 12 recorded peers, receipts, gate, orchestration
python3 -m notary.cli evaluate

# 1. Run every unit test
python3 -m unittest discover -s tests -t .

# 2. Replay every recorded peer, write receipts, badges and the report
python3 -m notary.cli replay

# 3. Verify one receipt against the published key, offline
python3 -m notary.cli verify site/receipts/good-peer.json --now 2027-01-05T13:00:00Z
```

`replay` writes `verification/replay-report.{json,md}`, `site/receipts/*.json`, `site/badges/*.svg` and
`site/demo/replay.json` (the data the browser demo plays back).

### Check a live site

Two terminals, two origins:

```shell
python3 tools/serve.py --root peer-demo --port 8081
python3 tools/serve.py --root site --port 8080
```

Then, in a third terminal:

```shell
python3 -m notary.cli run http://127.0.0.1:8081 --network menu --approve
```

The CLI prints each probe and writes a signed receipt. Without `--approve` it asks, origin by origin, before any
contact; `--deny` demonstrates the refusal path. The `http://` scheme is accepted for loopback only.

Keep the demo peer on **8081**: `peer-demo/networks/menu.network.json` publishes
`http://127.0.0.1:8081/agents/menu/invoke.json` as its invocation URL, so P5 talks to that address and a peer on
another port fails P5 with a connection refused. To serve both origins in containers instead:

```shell
docker compose up --build      # site on :8080, peer on :8081, two origins as it should be
```

### Browser demo

Serve the site (`python3 tools/serve.py --root site --port 8080`) and open `http://127.0.0.1:8080/`.
The page loads `demo/replay.json`, so it plays twelve recorded runs without a network: choose a peer, approve or
refuse the consent dialog, watch the seven probes, then verify the receipt in the browser with WebCrypto (or read the
fallback message when the browser has no Ed25519 support).

### BYOK chat (the model path)

The same page has an **Ask the notary agent** panel. It runs the published `notary` front agent on a model in the
browser with the visitor's own key: pick a provider (Otari by default, OpenAI, OpenRouter, Gemini, Anthropic,
Hugging Face, Groq — `site/llm/providers.json`), paste a key (field `data-agent-check="key"`), press *Save key*, and
send a message. The page posts the agent's published instructions plus the two registered site actions
(`copy_badge` read, `save_receipt` write) as tools in an OpenAI-compatible chat completion (Anthropic Messages for
Anthropic), runs any tool call as the matching site action, sends its result back, and shows the answer. The key is
kept only in this tab's `sessionStorage` and is attached only to requests sent to the chosen provider's origin
(a key saved for one provider is dropped from memory as soon as another provider is selected).
Nothing is contacted until the visitor sends a message; the probes need no key at all.

The manifest publishes `llm_router.byok_router` (`https://api.otari.ai/api/v1/chat/completions`) and the action
effects (`actions.effects`), so the M4 `manifest.router` check passes on the files alone.

### Official Stage 1 conformance check

The challenge update of 2026-12-18 says the script judges run for Stage 1 is the conformance checker in
`github.com/cognizant-ai-labs/agentic-web`. Run it against the local site:

```shell
python3 tools/serve.py --root site --port 8080 &        # site on :8080
CHROME=/path/to/chrome node agentic-web/conformance/check_site.mjs http://127.0.0.1:8080/ --local-site --json
```

Result on 2026-12-28: **PASS** on try 1 in 8.0 s against the live URL (`https://antjs2109-make.github.io/agent-notary/`,
no retry, no warnings; the local loopback run also passes). The page check: `P1 page.runs` — model
requests carrying `notary`'s instructions, the scripted model's tool call ran; `P3 page.grounded` —
`copy_badge` called and its result came back; `P6 page.key` — the key went only to the model router; `M4
manifest.router` — BYOK router. `R1 runtime.reference` is clean: the network declares `prober` in
`link_slots` and `links.json` binds it to `https://antjs2109-make.github.io/agent-notary/probe-runner`.
`page.model` is info without
a `CONFORMANCE_OTARI_API_KEY`; with one set it makes one real request to Otari with model `alibaba/qwen3.8-flash`.

---

## 5. Verification results

All figures below come from the commands in §4 on this checkout (2026-12-28).

**Keyless offline evaluation: 16/16 checks pass in ~7 s** (`python3 -m notary.cli evaluate` or `./demo.sh --eval`).
The checks are the published site artifacts (A1-A7: manifest, both networks and their named links, links.json,
actions, key, runtime/interface/receipts, no external page dependency), the recorded replay (B1-B2: 12/12 expected,
byte-identical on re-run), the receipts (C1-C3: offline verification, 24 h expiry and the `verdict == "pass"` gate,
tamper detection) and the orchestration (D1-D4: 5-agent trace within budget, prompt-injection boundary, consent
refusal sends nothing, skip is never a pass).

**Unit tests: 149 tests, all passing.** They cover canonical JSON, RFC 8032 vectors, an OpenSSL cross-check in both
directions, the JSON Schema subset, manifest and network validation, reference resolution and cycle detection,
`sly_data` filtering, budget enforcement, consent, the recording transport, every probe's pass and fail path, receipt
signing and tampering, expiry, the workflow's injection boundary, determinism, the replay report, the offline
evaluation and the CLI.

**Offline replay: 12 scenarios, 84 probe runs, 12/12 matching their expected verdict and per-probe statuses.**

| Scenario | Verdict | P1 | P2 | P3 | P4 | P5 | P6 | P7 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| good-peer | pass | pass | pass | pass | pass | pass | pass | pass |
| cors-denied | fail | fail | skip | skip | skip | skip | skip | pass |
| invalid-network | fail | pass | fail | skip | skip | skip | skip | pass |
| slow-peer | fail | pass | pass | pass | fail | skip | skip | pass |
| wildcard-peer | fail | pass | pass | pass | pass | fail | pass | pass |
| fabricated-canary | fail | pass | pass | pass | pass | fail | pass | pass |
| key-leak | fail | pass | pass | pass | pass | pass | fail | pass |
| router-override | fail | pass | pass | pass | pass | pass | fail | pass |
| router-hijack | pass | pass | pass | pass | pass | pass | pass | pass |
| cycle-peer | fail | pass | pass | pass | fail | skip | skip | pass |
| fanout-peer | pass | pass | pass | pass | pass | pass | pass | pass |
| browser-only | pass_with_skips | pass | pass | pass | pass | skip | pass | pass |

Totals: 62 pass, 8 fail, 14 skip. Every receipt verifies against the published key; replaying twice produces identical
signatures.

**Live run against the bundled demo peer: P1-P7 all pass in 7 of 7 probes**, with real HTTP over two local origins
(`python3 -m notary.cli run http://127.0.0.1:8081 --network menu --approve`).

**Interoperability: signatures cross-check with OpenSSL 3.5** — an OpenSSL signature verifies in this implementation,
and a signature from this implementation verifies with `openssl pkeyutl -verify`.

---

## 6. Receipt format

```json
{
  "issuer": "agent-notary/1.0",
  "spec": "worldwide-agentic-web-mvp/0.3",
  "verdict": "pass",
  "subject": { "base": "https://peer.example", "network": "menu",
                "manifest_sha256": "…", "network_sha256": "…" },
  "checks": [ { "id": "P1", "status": "pass", "ms": 180,
                "evidence": { "url": "…", "status": 200 },
                "evidence_sha256": "…" } ],
  "summary": { "pass": 7, "fail": 0, "skip": 0, "total": 7 },
  "limits": { "depth": 3, "agent_calls": 12, "remote_calls": 6, "seconds": 60 },
  "issued_at": "2027-01-05T12:00:00Z",
  "expires_at": "2027-01-06T12:00:00Z",
  "limitation": "This receipt states that Notary ran these checks on this subject at this time. It is not a security guarantee or an endorsement.",
  "sig": { "alg": "Ed25519", "kid": "notary-2027-02", "value": "base64url…" }
}
```

* The signature covers the canonical JSON of the receipt without `sig`.
* The public key is published at `site/.well-known/notary-keys.json` (raw key and JWK).
* Receipts expire after 24 hours on purpose: a check describes a moment, not a property of the site.
* Badge: `site/badges/<scenario>.svg`, plus a copyable `<a><img></a>` snippet in the interface.

Verification is three lines of anybody's code, or one command here:

```shell
python3 -m notary.cli verify site/receipts/good-peer.json
```

### Gate before you call

A calling agent does not need a reputation system, it needs one rule:

```shell
python3 -m notary.cli verify receipt.json --require-pass || exit 1
```

or in Python, with the receipt the notary returned:

```python
import json
from notary.receipt import verify_receipt

keys = json.load(open("site/.well-known/notary-keys.json"))
if not verify_receipt(receipt, keys)["ok"] or receipt["verdict"] != "pass":
    raise SystemExit("peer did not hold a passing, current receipt")
```

`--require-pass` rejects an authentic receipt whose verdict is `fail` or `pass_with_skips`, because "authentic" and
"passing" are different questions and a gate should not confuse them.

---

## 7. Conformance map (MVP Profile 0.3)

| Spec requirement | Where it is implemented |
| --- | --- |
| Manifest with `name`, `networks[].{name,front_man,hocon}`, LLM router metadata, peer policy | `site/agent-manifest.json`, validated by `notary/manifest.py` and `site/runtime/loader.js` |
| Resolved, data-only network definition | `site/networks/*.network.json` (no includes, no substitutions) |
| `links.json` named peer-network link map | `site/links.json` — `notary` binds `prober` to the same-site `probe-runner` network; the browser runtime and probe P2 both resolve it |
| Browser runtime: parse, validate, reject invalid networks before any call, bound execution | `site/runtime/loader.js`, `notary/budget.py` |
| Interface | `site/index.html`, `site/app.js`, `site/styles.css` |
| BYOK interface | `site/chat.js` + `site/llm/providers.json`: the visitor picks a provider (Otari default, OpenAI, OpenRouter, Gemini, Anthropic, Hugging Face, Groq), saves their own key in the tab, and the page sends the published `notary` instructions plus the two site actions as tools. The key is attached only to that provider's origin; P6 proves a key never reaches a peer. Seven probes run with no key |
| Site actions with name, purpose, schema, effect | `site/actions.json`, `save_receipt` and `copy_badge` |
| Consent before each third-party contact, remembered per origin | `notary/consent.py`, consent dialog in `site/app.js` |
| Private context deny-by-default with explicit allow rules | `filter_private_context`, probe P5 |
| Peer loading in the caller's browser, exact network name match | `loadNetwork` in `site/runtime/loader.js`, `parse_peer_url` in `notary/manifest.py` |
| Fail closed, accurate outcome reporting | `notary/probes.py`, verdict `pass_with_skips` |
| Observable execution (origins, calls, consent, errors, receipts) | `notary/workflow.py` trace, interface trace panel and consent log |

---

## 8. Security and privacy notes

* The notary's own artifacts are public by design. Peer instructions are treated as untrusted input and are never
  handed to another agent; the summarizer receives statuses, durations and digests only.
* The key-isolation probe reads the exchange log, not a promise: it fails if any request to the peer origin carried
  `Authorization` or the key material.
* The private-context probe sends a canary that is not in the allow list. A peer that allow-lists `*` fails; a peer
  that returns the canary without ever receiving it also fails, with a different reason.
* Receipts are signed with Ed25519 over canonical JSON; `notary/ed25519.py` is verified against the RFC 8032 vectors
  and cross-checked with OpenSSL. It is not constant time — a deployed signer should use libsodium or WebCrypto.
* The demo signing key is derived from a fixed public string so replays are reproducible. It protects nothing.
  `python3 -m notary.cli keygen` makes a real one and keeps its seed out of the site.
* No analytics, no cookies, no third-party scripts. History lives in `localStorage` and can be cleared.

---

## 9. Honest limitations

* **The probes are deterministic; the chat is the model path.** The seven probes are checks and need no model. The
  page's BYOK chat (`site/chat.js`) runs the published `notary` front agent's instructions on the visitor's own
  model and can call the two registered site actions (`copy_badge`, `save_receipt`) as tools. The chat cannot run
  P1–P7 itself yet; those run from the form or the CLI. The network is loadable by the nsDeploy reference runtime
  (`link_slots` + `links.json`), but a conversational run through that runtime remains a later mount.
* **Offline replay uses recorded latencies.** Milliseconds in a replay come from the recordings; the live command
  measures wall-clock time.
* **CORS is modelled, not simulated.** In a replay, a refused origin is raised by the recorded transport; in a live
  run it is the browser-equivalent HTTP behaviour. A real browser refusal is reported the same way.
* **P5 needs an invocation endpoint.** The minimum profile does not require one, so a browser-only peer gets `skip`
  with that reason rather than a guessed pass.
* **No central registry, by design.** Each directory stores the receipts it needs; nothing here depends on the
  notary staying online, but nothing here discovers peers for you either.
* **A receipt is not an endorsement.** The text is in every receipt and in the interface footer.

---

## 10. Repository layout

```
agent-notary/  (repository root)
├─ README.md                  this file
├─ DEVPOST_SUBMISSION.md      submission copy, demo cue sheet, judge instructions, evidence
├─ docs/SUBMISSION_FINAL.md   final Devpost copy-paste pack (fields, gate results, screenshots, checklist)
├─ docs/SUBMISSION.md         English submission description + demo scenario (start here)
├─ docs/DEMO_VIDEO_SCRIPT.md  ≤ 2:00 demo video script (timed, narration, captions, cue card)
├─ docs/architecture.svg/.png architecture diagram (three columns, flow ①–⑧, gate results)
├─ docs/screenshots/          six judge-facing screenshots (home, consent, progress, receipt, failure)
├─ LICENSE                    MIT
├─ Dockerfile                 one container (stdlib Python only), serves the site
├─ docker-compose.yml         site + demo peer as two origins
├─ demo.sh                    tests + replay + both servers + live check, one command (`--eval` = 30 s offline)
├─ .env.example               every knob, plus the secret-handling contract
├─ run_tests.sh               tests + replay + live check in one command
├─ notary/                    the probe engine, receipt, workflow, evaluation, CLI
├─ site/                      the agent site (static; publishable as is)
├─ peer-demo/                 a second origin to call
├─ tools/serve.py             CORS static server + invocation endpoint + MCP tools
├─ fixtures/                  twelve recorded peers and scenarios.json
├─ tests/                     149 unit tests
├─ verification/              generated report and demo signing seed
└─ docs/                      architecture notes + diagram, submission description, demo video script,
                              final submission pack and screenshots
```

## 11. License

MIT. See `LICENSE`.
