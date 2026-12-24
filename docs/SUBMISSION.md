# Agent Notary — submission description and demo scenario

**Cognizant Open Agentic Web Challenge** · submission window closes 2027-01-11 08:00 PT / 2027-01-12 01:00 KST
· judged Stage 1 (conformance, pass/fail) then Stage 2 (four equally weighted criteria).

This is the short, self-contained English submission description and the demo scenario. The full
copy-paste form answers, video cue sheet and evidence log live in `DEVPOST_SUBMISSION.md`; the
architecture notes are in `docs/architecture.md` (diagram: `docs/architecture.svg` / `.png`). The final
Devpost copy-paste pack with the 2026-12-25 gate results and screenshot list is `docs/SUBMISSION_FINAL.md`.
Everything here is reproducible from this
repository with no API key, no account, no third-party package and no network.

| | |
| --- | --- |
| Project name | **Agent Notary** |
| One line | Conformance checks and signed receipts for agentic websites. |
| Live site | _[PUBLIC HTTPS URL — to be filled in after deployment]_ |
| Source | _[GitHub repository URL — to be filled in after publishing]_ |
| Demo video | _[YouTube public URL — to be recorded, ≤ 2:00, entrant's own voice]_ |
| Prototype path | `agent-notary/` (this repository) |
| Verified on | 2026-12-23 (see §3) |

---

## 1. What it is

The Open Agentic Web specification (MVP Profile 0.3) defines how an agent site publishes a network
and how a browser loads another site's agents. It deliberately stops there. Before a caller's agent
contacts a peer, nothing tells the caller whether that peer's network resolves, whether its tool
schemas are valid, whether it will forward the private context it is sent, or whether it reports a
partial failure as success. Directories list peers; they do not check them.

**Agent Notary** is a conforming agent site that performs that check. Give it a peer's base URL and
network name, approve the contact, and it runs seven bounded probes in the caller's browser, records
an evidence digest and duration for each, and issues a short-lived Ed25519 receipt that anyone can
verify offline.

The receipt never depends on a model. Seven deterministic checks need no LLM, so `llm.router` is `null` and the
probes run with no key at all. For the model-driven path the profile asks a site to offer, the page also mounts a
BYOK chat: the visitor picks a provider (Otari by default, plus OpenAI, OpenRouter, Gemini, Anthropic, Hugging Face
and Groq), saves their own key in the tab, and the page runs the published `notary` front agent's instructions on
that model, offering the two registered site actions (`copy_badge`, `save_receipt`) as tools. The key is attached
only to the chosen provider's origin (probe P6 still fails the run if a credential ever reaches a peer). The
manifest publishes `llm_router.byok_router` and the action effects, and the official Stage 1 conformance script
(`conformance/check_site.mjs`) passes on the files and the page.

### The seven probes

| ID | Probe | Passes when |
| --- | --- | --- |
| P1 | Manifest published | `agent-manifest.json` is 200, JSON, schema-valid, unique network names |
| P2 | Network resolves | Declared `hocon` is valid, the front agent exists, every reference resolves (local, link in `links.json`, or absolute URL) |
| P3 | Invocation schemas | Every declared input schema is valid JSON Schema (a network with no schema is `skip`, not a pass) |
| P4 | Browser load | The graph instantiates: no cycle, depth ≤ 3, inside the 20 s load budget |
| P5 | Private context | A canary in `sly_data` is absent from both the request and the response; only allow-listed fields are forwarded |
| P6 | Key and router isolation | No credential or `Authorization` header reached the peer; the peer's declared router did not replace the caller's |
| P7 | Fail closed | Denied origin, composition cycle and over-budget fan-out each fail clearly and never as success |

Statuses are `pass`, `fail`, `skip`. A skipped probe is never counted as a pass; a run where every
executed check passed but something could not be checked gets the verdict `pass_with_skips`.
Budget, published in every receipt: depth 3, agent calls 12, remote calls 6, concurrency 2, 60 s
total, 20 s load.

### What the repository contains

* **`site/`** — the published agent site a browser loads: `agent-manifest.json` (two networks:
  `notary` and `probe-runner`), their resolved network definitions, `links.json`, `actions.json`,
  the browser runtime (`runtime/loader.js`), the interface (`index.html`, `app.js`, `chat.js`, `styles.css`),
  the BYOK provider list (`llm/providers.json`), the published verification key
  (`.well-known/notary-keys.json`), twelve recorded receipts, badges, and the offline replay data
  (`demo/replay.json`). Static files and no build step.
* **`notary/`** — the dependency-free Python 3 probe engine, receipt signer/verifier, multi-agent
  workflow and CLI (`evaluate`, `replay`, `run`, `verify`, `keygen`).
* **`peer-demo/`** — a second origin to call, so P5 and P6 exercise a real origin boundary.
* **`fixtures/`** — twelve recorded peers (one passing, ten failing a specific probe or failing
  closed, one browser-only peer that gets `pass_with_skips`) and the scenario table.
* **`tests/`** — 149 unit tests.
* **`tools/serve.py`** — CORS static server, the peer invocation endpoint and two MCP tools
  (`canonical_sha256`, `validate_json_schema`).

---

## 2. Run it in 30 seconds — no key, no network

Requirements: Python 3.9+ (developed on 3.12). Nothing to install.

```shell
cd agent-notary   # the repository root

# 1. 30-second keyless offline evaluation: site artifacts, 12 recorded peers, 7 probes,
#    agent orchestration trace, consent gate, Ed25519 receipts, expiry, tamper check, caller gate
./demo.sh --eval                 # same as: python3 -m notary.cli evaluate

# 2. Full unit suite (149 tests, includes the OpenSSL Ed25519 cross-check)
python3 -m unittest discover -s tests -t .

# 3. Full local demo: tests, replay, both origins, live 7-probe check, offline verify, browser page
./demo.sh                        # --check-only stops after the live check; --no-open skips the browser
```

The evaluation is offline by construction: the replay uses `FileTransport` over `fixtures/` with a
virtual clock, and receipts are verified against the key published inside `site/`. It prints one line
per check and exits non-zero if any check fails:

```
Replay : 12/12 scenarios matched expectation · 84 probe checks: 62 pass / 8 fail / 14 skip
Checks : 16/16 passed in ~7 s
EVALUATION PASS
```

### Browser page (offline)

```shell
python3 tools/serve.py --root site --port 8080
# open http://127.0.0.1:8080/
```

The page loads `demo/replay.json` and plays twelve recorded runs without a network: choose a
recorded peer, approve or refuse the consent dialog, watch P1–P7, verify the receipt in the browser
with WebCrypto (or read the fallback command), copy the badge embed code, keep the receipt in
history. The header pill turns `runtime ok · 2 networks · front "notary" · depth 1` when the browser
runtime has loaded and validated the published manifest and `notary` network, resolving its named
`prober` reference through `links.json`.

The second panel, **Ask the notary agent**, is the BYOK path: pick a provider, save your own key,
and the page sends the `notary` instructions plus the two site actions as tools to that provider.
Tool calls run as the matching site action (`copy_badge`, `save_receipt`). Nothing is sent until
the visitor sends a message, and the key stays in this tab's `sessionStorage`.

### Live check against the bundled demo peer (two origins)

```shell
python3 tools/serve.py --root peer-demo --port 8081     # terminal 1
python3 tools/serve.py --root site --port 8080          # terminal 2
python3 -m notary.cli run http://127.0.0.1:8081 --network menu --approve   # terminal 3
python3 -m notary.cli verify verification/live-receipt.json
```

Or in containers: `docker compose up --build` (site on :8080, peer on :8081).

---

## 3. Verification results (2026-12-23)

| Check | Command | Result |
| --- | --- | --- |
| Offline evaluation | `python3 -m notary.cli evaluate` | **16/16 checks PASS** in ~7 s · `EVALUATION PASS` |
| Unit + integration tests | `python3 -m unittest discover -s tests -t .` | **Ran 149 tests … OK** (~45–55 s, includes OpenSSL cross-check) |
| Official Stage 1 conformance | `node conformance/check_site.mjs http://127.0.0.1:8080/ --local-site` | **PASS** on try 1 (~7 s): `page.runs`, `page.grounded`, `page.key`, `manifest.router` pass; only `S2 site.https` warns (local HTTP); `page.model` skipped (no key set) |
| Offline replay | `python3 -m notary.cli replay` | **OK: 12/12 scenarios matched. 62 pass / 8 fail / 14 skip** across 84 probe checks |
| Determinism | second replay in `evaluate` | all 12 receipt signatures byte-identical on re-run |
| Receipts verify offline | `verify_receipt` at issued+1h | 12/12 verified against `site/.well-known/notary-keys.json` |
| Expiry + caller gate | `verify --require-pass` semantics | 25 h-old receipt reported expired; gate accepts good-peer (`pass`), rejects browser-only (`pass_with_skips`) and cors-denied (`fail`) |
| Tamper detection | modified `subject.base` | rejected: `bad_signature` |
| Prompt-injection boundary | checklist D2 | peer-written instructions never appear in summary, trace, consent log or receipt |
| Consent before contact | checklist D3 | refusal → verdict `fail`, P1 `consent_denied`, **0 remote calls**, decision logged |
| Live check, two origins | `notary.cli run http://127.0.0.1:8081 --network menu --approve` | **7/7 probes pass**, receipt verifies offline |
| Ed25519 interoperability | `tests/test_ed25519_openssl.py` | passes in both directions against OpenSSL 3.x |
| Secret scan | §6 below | 0 secrets / 0 personal data in the repository |

The sixteen evaluation checks, grouped as the command prints them:

| Group | ID | What it proves |
| --- | --- | --- |
| A. Published site artifacts | A1 | manifest valid; spec `worldwide-agentic-web-mvp/0.3`; `byok: true`, `router: null`, `llm_router.byok_router` set |
| | A2 | both declared networks resolve; named links resolve; no cycle; depth within 3 |
| | A3 | `links.json` valid and binds `prober` → the same-site `probe-runner` network |
| | A4 | `actions.json` matches the manifest; each action has purpose, effect and input schema |
| | A5 | verification key published (Ed25519 raw key + JWK) |
| | A6 | runtime loader, interface, 12 receipts, 12 badges, replay data all present and consistent |
| | A7 | the page loads no external script, style or network resource (no CDN, no analytics); BYOK endpoints are https-only and contacted only after the visitor saves a key |
| B. Replay | B1 | 12/12 recorded peers match expected verdict and per-probe statuses |
| | B2 | second replay is byte-identical (virtual clock + recorded transport) |
| C. Receipts | C1 | all 12 receipts verify offline against the published key |
| | C2 | 24 h expiry enforced; gate accepts only a fresh `verdict == "pass"` |
| | C3 | a modified receipt is rejected (`bad_signature`) |
| D. Orchestration | D1 | 5 agents, 7 hand-offs, input/output digest per hand-off, inside the published budget |
| | D2 | prompt-injection boundary: peer instructions stay in the prober |
| | D3 | consent before contact; refusal sends nothing |
| | D4 | `skip` is never a plain pass (`browser-only` → `pass_with_skips`) |

### Replay table (12 recorded peers)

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

---

## 4. Demo scenario (submission video, ≤ 2:00)

Rules that shape this: the video must be **two minutes or less**, must show the project **running in
a browser**, and must be **the entrant explaining it** in their own voice; no unlicensed music or
third-party marks. Record at 1920×1080, browser zoom 110 %, notifications off, one tab per scene,
address bar visible. The full cue sheet is `docs/DEMO_VIDEO_SCRIPT.md` (the older shorter guide is `docs/demo-script.md`).

| Time | Screen | Narration |
| --- | --- | --- |
| 0:00–0:12 | Spec line "a caller can locate and validate a peer without a central registry" next to a directory listing | "The agentic web can find other agents. It cannot yet check them. A directory lists a peer; nothing tells you whether its network actually runs." |
| 0:12–0:26 | Agent Notary home, URL field, then the consent dialog opening on top | "Agent Notary is an agent site that checks another agent site — in my browser, with my consent, before I call it." |
| 0:26–0:48 | Probe list filling in: P1–P4 pass, P5 shows the canary withheld, P6 shows zero credential headers | "Seven bounded checks: manifest, network resolution, invocation schemas, browser load, private context, key isolation, and fail-closed behaviour. Each one records an evidence digest." |
| 0:48–1:04 | Receipt card; press "Verify this receipt"; the note turns green | "The result is a signed receipt, valid for 24 hours, verifiable offline against a published key. No registry, no account." |
| 1:04–1:22 | `wildcard-peer`: P5 turns red with the reason | "When a peer allows itself every private field, the canary is forwarded — and the receipt says so, with the rule that caused it." |
| 1:22–1:40 | `cors-denied`: everything after P1 is skipped, never passed | "And when something cannot be checked, it is marked skipped, never passed. That distinction is the whole design." |
| 1:40–1:55 | Badge dropped into a mock directory card; receipt JSON next to a terminal `notary.cli run …` | "Any directory can require a receipt before listing, and the same checks run from a command line against a live site." |
| 1:55–2:00 | Title card: Agent Notary — verification as a first-class artifact | Silence, or "Thank you." |

Optional appendix (not part of the submission cut): run `./demo.sh --eval` on screen — 16/16 checks
in about eight seconds with no network, no key — then `./demo.sh` for the live 7/7 check.

### What the 30-second offline evaluation shows an evaluator

`./demo.sh --eval` (or `python3 -m notary.cli evaluate`) is the first thing a judge can press:

1. **Artifacts (A1–A7).** The published site is read from disk: manifest, both networks with their
   named link `prober → probe-runner`, links, actions, verification key, runtime loader, interface,
   receipts, badges, replay data — and the page has no external dependency.
2. **Replay (B1–B2).** Twelve recorded peers are replayed through the real probe engine, workflow
   and Ed25519 signer, and checked against their expected per-probe statuses; a second replay
   produces byte-identical signatures.
3. **Receipts (C1–C3).** Every receipt verifies against the published key, expires after 24 hours,
   is rejected when modified, and the caller gate (`verdict == "pass"`) accepts only a fresh pass.
4. **Orchestration (D1–D4).** The five-agent workflow (intake → notary → prober → summarizer →
   receipt_writer) is printed with its budget; peer instructions never reach the summarizer; refusing
   consent sends zero requests; a skipped probe yields `pass_with_skips`, not `pass`.

---

## 5. Conformance map (MVP Profile 0.3)

| Spec requirement | Where it is implemented |
| --- | --- |
| Manifest with `name`, `networks[].{name,front_man,hocon}`, LLM router metadata, peer policy | `site/agent-manifest.json`, validated by `notary/manifest.py` and `site/runtime/loader.js` |
| Resolved, data-only network definition | `site/networks/notary.network.json`, `site/networks/probe-runner.network.json` |
| `links.json` peer-network link map | `site/links.json` — named `prober` → same-site `probe-runner` network, `demo-peer` → a peer network |
| Browser runtime: parse, validate, resolve named network and named links, reject before any call, bound execution | `site/runtime/loader.js`, `notary/budget.py` |
| Interface | `site/index.html`, `site/app.js`, `site/styles.css` |
| BYOK interface | `site/chat.js`, `site/llm/providers.json`: visitor picks the provider, key stays in the tab and on that provider's requests; `llm_router.byok_router` in the manifest |
| Site actions with name, purpose, schema, effect | `site/actions.json` (`save_receipt`, `copy_badge`) |
| Consent before each third-party origin contact, remembered per origin | `notary/consent.py`, consent dialog in `site/app.js` |
| Private context deny-by-default with explicit allow rules | `filter_private_context`, probe P5 |
| Peer loading in the caller's browser, exact network name match | `loadNetwork` in `site/runtime/loader.js`, `parse_peer_url` in `notary/manifest.py` |
| Fail closed, accurate outcome reporting | `notary/probes.py`, verdict `pass_with_skips` |
| Observable execution (origins, calls, consent, errors, receipts) | `notary/workflow.py` trace, interface trace panel and consent log |

## 6. Security and privacy notes

* The notary's own artifacts are public by design. Peer instructions are treated as untrusted input
  and never handed to another agent; the summarizer receives statuses, durations and digests only.
* P6 reads the exchange log rather than a promise: it fails if any request to the peer origin
  carried `Authorization` or key material. The log stores header names, a "credential seen" boolean
  and body digests — never the value.
* The demo signing key is derived from a fixed public string so replays are reproducible; the seed
  under `verification/keys/` is git-ignored. Before deployment, generate a real key with
  `python3 -m notary.cli keygen --out site/.well-known --kid notary-2027-02` and re-issue receipts.
* No analytics, no cookies, no third-party scripts. Receipt history lives in `localStorage` and can be cleared.
* The BYOK chat keeps the visitor's key in the tab's `sessionStorage` and attaches it only to the request to the
  chosen provider's origin (a key saved for one provider is dropped from memory when another provider is
  selected, so it cannot be sent to a different provider); the official conformance check's `page.key` probe
  confirms the key goes nowhere else. Nothing in the repository holds a publisher key.
* Secret and personal-data scan before every commit: no API keys, tokens, phone numbers, resident
  number, personal email addresses or names; the only `sk-or-v1-…` strings are the recorded fixture
  placeholder `sk-or-v1-RECORDED-KEY-NOT-A-REAL-SECRET`.

## 7. Honest limitations

* **The probes need no model; the chat is the model path.** The seven probes are deterministic checks and need no
  model. The BYOK chat runs the published `notary` instructions on the visitor's model and calls the two site
  actions; it cannot run P1–P7 itself yet. A model-driven run through the nsDeploy reference runtime remains a
  later mount (the network declares `prober` in `link_slots` and `links.json` so that runtime can load it).
* **BYOK is visitor-supplied.** There is no publisher-funded default model; without a key the chat asks for one
  and the probes still work. Any OpenAI-compatible provider or Anthropic can be the router they pick.
* **Offline replay uses recorded latencies.** Milliseconds in a replay come from the recordings; the
  live command measures wall-clock time.
* **CORS is modelled in replay and real over HTTP.** A refused origin is reported `skip`/`fail` with
  the reason, never worked around.
* **P5 needs an invocation endpoint on the peer.** A browser-only peer gets `skip` with that reason.
* **No central registry, by design.** Each directory stores the receipts it needs.
* **A receipt is not an endorsement.** The limitation text is in every receipt and in the footer.
* **Not deployed yet.** No public URL exists; deployment is the remaining engineering step.

## 8. Remaining submission steps (need the user's go-ahead)

1. **Publish `site/` over HTTPS** (GitHub Pages, Cloudflare Pages or any static host) with
   `Access-Control-Allow-Origin: *` on the JSON/SVG/JS artifacts. Keep `site/.well-known/` and
   `site/receipts/` public.
1a. **Run the official Stage 1 script on the deployed URL:**
   `git clone --depth 1 https://github.com/cognizant-ai-labs/agentic-web && node agentic-web/conformance/check_site.mjs https://<host>/`
   → must be `PASS`; with a `CONFORMANCE_OTARI_API_KEY` set, `page.model` also confirms Otari accepts the chat request.
2. **Point the placeholders at the deployed origin:** `site/links.json` (`prober` →
   `https://<host>/probe-runner`), `site/agent-manifest.json` `peer_policy.allow` and `allowed_peers`
   (the MCP origin), and `notary.network.json`'s MCP placeholder URL if an MCP endpoint is published.
3. **Generate a real signing key** (`keygen`), re-run `python3 -m notary.cli replay` to re-issue
   receipts, and keep the seed out of the repository.
4. **Capture four screenshots:** home (URL field, two networks, "runtime ok"), consent dialog with
   probe progress, receipt plus offline verify, and a failing probe (`cors-denied` is clearest).
5. **Record the ≤ 2:00 video** in the entrant's own voice with the page running in a real browser,
   upload it public on YouTube.
6. **Fill the bracketed fields in `DEVPOST_SUBMISSION.md`** (live URL, source URL, video URL,
   screenshots) and submit on Devpost; keep the host reachable through 2027-01-18 17:00 PT.
