# Agent Notary — Devpost submission package

**Open Agentic Web Challenge (Cognizant)** · submission window closes
2027-01-11 08:00 PT / **2027-01-12 01:00 KST** · judged Stage 1 (spec conformance, pass/fail) then
Stage 2 (four equally weighted criteria).

This file is the whole submission in one place: the copy-paste form answers, the demo video cue
sheet, the judge-facing run instructions, and the evidence behind every number. It is deployed at
https://antjs2109-make.github.io/agent-notary/ (source: https://github.com/antjs2109-make/agent-notary);
the prototype also runs from this repository with no keys, no network and no third-party packages.

| | |
| --- | --- |
| Project name | **Agent Notary** |
| Track / stack requirement | none — the specification requires published JSON + a browser runtime + an interface, not a framework |
| Live site | **https://antjs2109-make.github.io/agent-notary/** (GitHub Pages, deployed 2026-12-28) |
| Source | **https://github.com/antjs2109-make/agent-notary** (public, MIT) |
| Demo video | _[YouTube public URL — fill in after recording]_ |
| Screenshots | `docs/screenshots/` 01–06 (re-captured 2026-12-28): home, consent + progress, receipt + verify, a failing probe |
| Prototype path | `agent-notary/` (this repository) |
| Verification | **16/16 offline checks · 149 unit tests · 12/12 recorded peers replayed · 7/7 live probes · official Stage 1 conformance check PASS on the live URL (2026-12-28, try 1) · receipts verify offline against key `notary-2027-02`** |

---

## 0. Rules re-checked on 2026-12-23 (Devpost page, `/rules`, `/updates`, official conformance script)

| Item | Verified value 2026-12-23 | Consequence for this entry |
| --- | --- | --- |
| Submission window | **unchanged** — 2027-01-11 08:00 PT = **2027-01-12 01:00 KST** (16:00 UTC) | D-20 at check time |
| Judging | 2027-01-11 10:00 PT → 01-18 17:00 PT; winners ~01-19; keep the site live 01-11 → at least 01-18 | unchanged |
| Eligibility / cost | unchanged — age of majority, individual allowed, Korea eligible, no purchase or payment | unchanged |
| Participants | **8,403** on the Devpost page (2026-12-23 23:56 KST; 4,658 on 11-25; 4,890 on 12-10; 8,056 on 12-23 00:58) | field has grown; Stage 1 conformance is the gate |
| Prize fund | **$13,000** including Otari credits: 1st $5,000 + $1,500 credit + F1 swag (replica helmet, signed cap, pullover); 2nd $3,000 + $750; 3rd $2,000 + $500; Employee prize $250 credit. Otari credit codes for the first 100 are gone | cash unchanged; swag added |
| **Stage 1 script (new)** | Update 2026-12-18: **"this is the script that will be run for Stage 1"** — `node conformance/check_site.mjs https://your-site.example/` from `github.com/cognizant-ai-labs/agentic-web` | **must pass**; it checks files *and* drives the page in headless Chrome |
| Office-hour FAQ 2026-12-17 | No-key demo alone is not enough: the page must run its published network on a model when a visitor brings a key; a chat message in / answer out; judges bring their own key; a key must go straight to the provider (never the site's server); a persona switch for two-role flows is encouraged; AI-written code is allowed | added the BYOK chat panel (see below) |

### Stage 1 conformance result (2026-12-23, local site)

`node conformance/check_site.mjs http://127.0.0.1:8080/ --local-site` → **PASS** on try 1 (~7 s).
Before this check the same script failed `M4 manifest.router` and `P1 page.runs` because the page sent no model
request when started. Fixed the same day:

* `site/agent-manifest.json` now publishes `llm_router.byok_router` (Otari, `https://api.otari.ai/api/v1/chat/completions`)
  and `actions.effects` (`copy_badge` read, `save_receipt` write).
* `site/chat.js` + `site/llm/providers.json` add the **Ask the notary agent** panel: the visitor picks a provider
  (Otari default, OpenAI, OpenRouter, Gemini, Anthropic, Hugging Face, Groq), saves their own key in the tab, and the
  page sends the published `notary` agent's instructions plus the two registered site actions as tools as an
  OpenAI-compatible chat completion (Anthropic Messages for Anthropic). Tool calls run as the matching site action
  and their results go back to the model. The key is attached only to the chosen provider's origin.
* The check reports: `P1 page.runs` pass (5 model requests to api.otari.ai carrying notary's instructions; the scripted
  model's tool call ran), `P3 page.grounded` pass (`copy_badge` called and its result came back), `P6 page.key` pass
  (key went only to the model router), `M4 manifest.router` pass (BYOK router). Only `S2 site.https` (local HTTP)
  remains as a warning. `page.model` is skipped locally because no `CONFORMANCE_OTARI_API_KEY` is set.

Audit 2026-12-23 (23:xx KST, local only): `R1 runtime.reference` is now clean too — `site/networks/notary.network.json`
declares `link_slots.prober` and the deployed site binds it in `links.json` to the same-site `probe-runner` network, so the nsDeploy
reference runtime loads the network. (Deployed 2026-12-28: `links.json` `prober` → `https://antjs2109-make.github.io/agent-notary/probe-runner`,
`peer_policy.allow` / `allowed_peers` → `https://antjs2109-make.github.io`, the placeholder MCP entry dropped; official Stage 1
`check_site.mjs https://antjs2109-make.github.io/agent-notary/` → **PASS, try 1, 2026-12-28T12:56:05Z**, `verification/conformance-check-20261228.json`.) `site/chat.js` now binds a saved key to the provider it was saved for (switching
providers drops it from memory instead of sending it to another provider's origin), 149 unit tests (3 new), and the
LICENSE copyright holder is the project, not a personal name. Re-run after the edits: **PASS** on try 1, 7.0 s.

---

## 0b. Earlier rules re-check (2026-12-14)

| Item | Verified value | Consequence for this entry |
| --- | --- | --- |
| Submission window | 2026-11-11 20:00 PT → **2027-01-11 08:00 PT = 2027-01-12 01:00 KST** | still open, 29 days at check time |
| Judging | 2027-01-11 → 01-18 17:00 PT; winners ~01-19 | no action after submission except the hosted site staying up |
| Cost | **"NO PURCHASE OR PAYMENT NECESSARY"**; Otari account and credits **optional** | no paid API or paid account is needed → execution condition met |
| Eligibility | age of majority; excluded: Brazil, Quebec, Russia, Crimea, Cuba, Iran, **North Korea**, OFAC-sanctioned countries | **South Korea is eligible**; individual entry allowed |
| Submission | public site URL with (a) public `.json` network description, (b) a browser `runtime`, (c) a user/agent interface, (d) optional LLM/key config; English text description; **< 2 min public YouTube video with the entrant speaking**; ≥ 1 screenshot | all but the video and screenshots are built; those need the deployed origin |
| Judging | **Stage 1 pass/fail**: conforming open agentic website. **Stage 2**: Technological Implementation, Design, Potential Impact, **Quality of the Idea** — four criteria, equal weight; ties broken by the first | this entry optimises Stage 1 conformance first, then Impact/Design |
| Testing | project must stay freely accessible for judging until the judging period ends | keep the host up until 2027-01-18 |
| Prizes | $10,000 cash total: 1st $5,000 (+$1,500 Otari credits), 2nd $3,000 (+$750), 3rd $2,000 (+$500), plus swag | — |
| Multiple submissions | allowed, but each must be substantially different | this is the only entry |
| IP | entrant keeps ownership; sponsor gets a non-exclusive judging licence and 3-year promotional use | no assignment of ownership |

### Conformance note (spec version)

The published profile is **MVP Profile 0.3, dated 18 November 2026**, while the Devpost rules fix conformance to the
specification "as of the start of the Submission Period" (11 November 2026). The manifest therefore declares
`"spec": "worldwide-agentic-web-mvp/0.3"` and the site satisfies the file set required by both readings:
`agent-manifest.json` (one or more networks with `name`, `front_man`, `hocon`), a resolved data-only network
definition in JSON, `links.json`, a browser runtime, registered site actions, and CORS-enabled public artifacts.
If a judge tests against the 11 November draft, no required artifact is missing.

One deliberate change was made on 2026-12-14: the manifest no longer points `llm.router` at a placeholder host.
The seven probes are deterministic and call no model, so `llm.router` stays `null` and `byok: true`. Since
2026-12-23 the manifest also publishes `llm_router.byok_router` (Otari) and the page mounts a real BYOK chat
(`site/chat.js`, `site/llm/providers.json`) that runs the published `notary` front agent on the model the visitor
chooses, with the visitor's own key. The deterministic probes and their receipts still never depend on the model.

### Deployment checklist (done 2026-12-28 — live at https://antjs2109-make.github.io/agent-notary/)

1. [x] Publish `site/` over HTTPS (GitHub Pages, `gh-pages` branch = `site/` subtree). `site/.well-known/` and
   `site/receipts/` are public; GitHub Pages sends `Access-Control-Allow-Origin: *` (verified 200 + header on
   `/`, `/agent-manifest.json`, `/.well-known/notary-keys.json`, `/links.json`, `/networks/notary.network.json`,
   `/receipts/good-peer.json`, `/demo/replay.json`). `site/.nojekyll` keeps `.well-known/` served.
2. [x] `peer_policy.allow` in `site/agent-manifest.json` → `https://antjs2109-make.github.io` (the only origin the
   static site contacts is its own same-site `probe-runner` network).
2a. [x] Placeholder hosts replaced: `site/links.json` `prober` → `https://antjs2109-make.github.io/agent-notary/probe-runner`;
   `allowed_peers` → `https://antjs2109-make.github.io`; the placeholder MCP entry (`https://mcp.notary.example/mcp`) was
   dropped from `site/networks/notary.network.json` because no MCP endpoint is published on static hosting.
3. [ ] Record the video (< 2 min, you speaking, the site running in a real browser) and upload it public on YouTube.
3a. [x] Official Stage 1 script on the deployed URL: `node conformance/check_site.mjs https://antjs2109-make.github.io/agent-notary/` → **PASS, try 1** (2026-12-28T12:56:05Z) → `verification/conformance-check-20261228.json`.
4. [x] Screenshots 01–06 re-captured for the deployed key (`notary-2027-02`).
5. [ ] Fill the YouTube field in the table above, then submit on Devpost and leave the host up until 2027-01-18.

---

## 1. Form answers (copy-paste)

### Project name

```
Agent Notary
```

### Elevator pitch (≤ 200 characters)

```
Agent Notary checks another agent site in your browser — seven bounded probes, a private-context
canary, a key-isolation check — and issues an Ed25519 receipt anyone can verify offline.
```

### Inspiration

```
The Open Agentic Web specification defines how an agent site publishes a network and how a browser
can load another site's agents. It deliberately stops there. Before my agent calls yours, I still
cannot tell whether your network resolves, whether your tool schemas are valid, whether the private
fields I attach will be forwarded, or whether a timeout will be reported as success. Directories
list peers; they do not check them.

A receipt felt like the missing artifact: small, signed, expiring, and independent of any registry.
```

### What it does

```
Give Agent Notary a peer's base URL and network name. It asks for consent, naming the origin, the
purpose and the fields it will send, then runs seven bounded probes in your browser:

P1 manifest published and machine readable
P2 network definition resolves, front agent exists, every reference resolves
P3 every declared invocation schema is valid JSON Schema
P4 the peer graph loads in the browser runtime, without a cycle, inside the depth and load budget
P5 private context stays private — a canary that no peer may receive is attached to a delegated
   request and must appear in neither the request nor the response
P6 the visitor's router key and router choice stay with the visitor — the request log must show no
   credential or Authorization header reaching the peer, and the peer's own router declaration must
   not take effect
P7 refused origins, composition cycles and over-budget fan-outs fail closed, with a clear error and
   never a partial success

Each probe records an evidence digest and a duration. The result is a verdict (pass,
pass_with_skips, fail), a signed Ed25519 receipt valid for 24 hours, an embeddable badge, and a
history kept in the browser. The receipt can be verified offline against a published key, using
WebCrypto in the page or one command on a laptop.

The notary is also an agent site in its own right: it publishes a manifest, two networks, links.json
and actions.json (two registered site actions: save_receipt, copy_badge), and can be called
by another agent's network instead of by a person. The bundled local server (tools/serve.py) also
exposes two MCP tools (canonical_sha256, validate_json_schema); the static deployment grounds on the
site actions and calls only its own origin.
```

### How I built it

```
The site is static: no build step, no framework. A manifest, two network definitions (notary and
probe-runner), links.json, actions.json, a small runtime that parses, validates, resolves an exact
network name and enforces limits, and a vanilla JavaScript interface with a consent dialog, live
probe progress, an evidence panel, offline verification and a badge builder.

The probe engine is Python 3 with the standard library only. It contains a single canonical-JSON
rule, a JSON Schema subset, manifest and network validators, reference resolution and cycle
detection, a deny-by-default private-context filter, a consent gate, two transports (recorded and
live) with a request log that stores header names and body digests rather than secrets, and an
execution budget with an injected clock.

Receipts are signed with Ed25519 implemented from RFC 8032 and checked against the RFC test vectors
and against OpenSSL in both directions. Because the clock and the transport are injected, an offline
replay produces the same milliseconds, the same evidence hashes and the same signature on every
machine.

Verification in this repository: 16/16 keyless offline checks passing (`./demo.sh --eval`, ~7 s); 149 unit tests passing; twelve recorded peers replayed end to end
(84 probe runs, 62 pass, 8 fail, 14 skip, all twelve matching their expected per-probe statuses); a
live run against a second origin passing 7 of 7 probes; every receipt verifying against the
published key; byte-identical replays; and the official Stage 1 conformance script
(`node conformance/check_site.mjs`, 2026-12-28) passing on the live URL
https://antjs2109-make.github.io/agent-notary/ (try 1, no retry).
```

### Challenges I ran into

```
Making "what was checked" reproducible. Milliseconds are part of the evidence, so a real clock makes
two runs of the same input produce different receipts. Injecting a virtual clock and recording
latencies with each fixture was the only way to keep the receipt honest and still comparable.

Keeping "not checked" from looking like "fine". A CORS refusal, a slow peer or a missing invocation
endpoint means part of the trust boundary was never exercised. I made skip a first-class status,
never counted it as a pass, and added a third verdict (pass_with_skips) so the difference is
impossible to miss.

CORS is a wall, not a bug. A refused origin cannot be worked around in a browser, so the receipt has
to say plainly what it could not check instead of implying coverage it does not have.

Treating published peer instructions as hostile. They are public by design and can attempt to
manipulate the caller's model, so they stay inside the prober and never reach the agent that writes
the summary.
```

### Accomplishments I'm proud of

```
A probe that catches a real class of failure a link checker cannot: two recorded peers fail the
private-context probe for different reasons — one allow-lists every private field, the other returns
a canary it was never sent. Two more fail the key-isolation probe — one leaks the key through a
broken runtime, the other lets the peer manifest replace the caller's router. The same peer passes
when the runtime is correct.

Receipts that verify offline, in the page and on the command line, with a key document a browser can
consume directly.

Reproducibility: twelve scenarios, identical signature bytes on re-run, 149 tests, and a report a
reader can regenerate with two commands.
```

### What I learned

```
The hard part of agent trust is not cryptography. It is agreeing on what a check means, and
reporting the absence of a check as absence. The 24-hour expiry turned out to matter more than
expected: a receipt that cannot be kept forces the caller to look again, which is the honest
behaviour for a claim about a moment.
```

### What's next

```
Mount the probe engine as a tool the conversational front agent can call, so a model-driven run can
drive P1–P7 too while the receipt stays deterministic. The BYOK chat already runs the published notary
instructions on the visitor's own model and calls the two registered site actions.

Publish the probe suite as a reusable validator so a publisher can self-check before deploying, and
ship a three-line gate for calling agents: run the notary, require verdict == pass, then call the
peer.

Add probes I left out on purpose: hash pinning of published artifacts, model-policy negotiation, and
MCP authentication disclosure.
```

### Built with

```
Python 3 (standard library only), HTML, CSS, JavaScript modules, WebCrypto (Ed25519), JSON Schema,
MCP, Ed25519 (RFC 8032), CORS, Docker, any static host (GitHub Pages, Netlify, Cloudflare Pages)
```

### Try it out — judge instructions

```
The fastest path proves the engine in about 90 seconds and needs no key, no account and no network.

1. One command (macOS / Linux, Python 3.9+, standard library only)
   ./demo.sh --eval
   It runs the 16-check keyless offline evaluation in about eight seconds (no network, no key),
   then ./demo.sh runs 149 unit tests, replays twelve recorded peers, starts the site on http://127.0.0.1:8080
   and the demo peer on http://127.0.0.1:8081, runs a live 7-probe check against that peer, verifies
   the receipt offline, and leaves both servers up. Ctrl-C stops them.

   Windows (PowerShell):
   python -m unittest discover -s tests -t .
   python -m notary.cli replay
   python tools/serve.py --root peer-demo --port 8081        (separate window)
   python tools/serve.py --root site --port 8080             (separate window)
   start http://127.0.0.1:8080/

2. Docker (same two origins, nothing to install)
   docker compose up --build
   open http://127.0.0.1:8080/

3. In the page: pick a recorded peer -> read the consent dialog -> Start -> watch P1-P7 ->
   "Verify this receipt" -> "Copy badge". A run is kept in History.
   Optional BYOK chat: in "Ask the notary agent" pick a provider (Otari by default), paste your own
   key and press "Save key", then ask. The key stays in this tab and is sent only to that provider;
   no key is needed for any of the probes.

4. From a shell, the same probes against a live site:
   python3 -m notary.cli run http://127.0.0.1:8081 --network menu --approve
   python3 -m notary.cli verify <receipt.json>

No API key is used anywhere. The probes are deterministic checks, so there is nothing to bill and
nothing to leak; that is also why P6 can prove a credential never travelled. The chat panel is the only
place a key is used, and only the visitor's own key goes to the provider they picked.
```

---

## 2. Technical stack, mapped to the specification

The specification does not mandate a framework. It mandates published, machine-readable artifacts and
a browser that can run them. What is here, and where:

| Specification requirement | Where it is implemented | State |
| --- | --- | --- |
| Public `agent-manifest.json` with networks | `site/agent-manifest.json` | published, CORS |
| Network definitions (`front_man`, `hocon`) | `site/networks/notary.*`, `site/networks/probe-runner.*` | published |
| Browser runtime: parse, validate, resolve | `site/runtime/loader.js` | implemented |
| Interface: entry, consent, progress, evidence, receipt, verify, badge, history | `site/index.html`, `site/app.js` | implemented |
| Actions + MCP tools | `site/actions.json`, `tools/serve.py` (`/mcp`) | implemented locally |
| Peer links | `site/links.json` | published |
| Published verification key | `site/.well-known/notary-keys.json` | published |
| Receipts | `site/receipts/*.json`, Ed25519 over canonical JSON | implemented, offline-verifiable |
| Probe engine | `notary/` (Python 3 stdlib) | implemented, tested |
| Offline replay of recorded peers | `fixtures/`, `notary/scenario.py` | 12/12 |
| BYOK router | `site/llm/providers.json`, `site/chat.js`, `llm_router.byok_router` | implemented (7 providers, Otari default; OpenAI-compatible + Anthropic Messages) |
| Public HTTPS deployment | https://antjs2109-make.github.io/agent-notary/ (GitHub Pages `gh-pages` = `site/`) | **live, 2026-12-28** |

Runtime surface: nothing to build, no `node_modules`, no CDN, no analytics, no cookies. The site is
static files (manifest, two networks, links, actions, provider list, interface, chat, runtime, styles, two
`.well-known` documents) plus `demo/replay.json`; the engine is about 3,000 lines of Python across
fifteen modules.

---

## 3. Demo video cue sheet

**Read this first — the rule is hard.** The challenge rules require a video of **two minutes or
less**, showing the project running in a browser, explained by the entrant; anything past two minutes
is not judged. So the sheet below is a three-minute shoot plan whose **submission cut ends at 2:00**,
with the third minute kept as optional appendix material (a judge-facing walkthrough you can post
alongside, not the submission).

Rules that shape it: ≤ 2:00 for the submission (rules §4), the entrant's own voice (the FAQ allows a
voiceover tool, the rules say "the Entrant explaining" — use your own voice), a scene of the project
running **in a browser**, no unlicensed music or third-party marks.

Record at 1920×1080, browser zoom 110 %, notifications off, one tab per scene, address bar visible.

### 0:00–2:00 — the submission cut

| Time | Screen | Narration (say it, don't read it) |
| --- | --- | --- |
| 0:00–0:10 | Title card over the spec line "a caller can locate and validate a peer without a central registry" | "The agentic web can find other agents. It cannot yet check them." |
| 0:10–0:22 | A directory-style listing, then Agent Notary's home with the URL field | "A directory lists a peer. Nothing tells you whether its network actually runs. So I built the check." |
| 0:22–0:34 | Type a peer URL, press Start, consent dialog appears on top and is read aloud | "It names the origin, the purpose and the fields it will send — and asks before anything leaves the browser." |
| 0:34–1:00 | Probe list filling in: P1-P4 green, P5 shows the canary withheld, P6 shows zero credential headers | "Seven bounded probes: manifest, network resolution, schemas, browser load, private context, key isolation, fail-closed. Each records an evidence digest and a duration." |
| 1:00–1:16 | Receipt card, press "Verify this receipt", the note turns green | "The result is a signed receipt, valid for 24 hours, verifiable offline against a published key. No registry, no account." |
| 1:16–1:36 | The peer that allow-lists every private field: P5 turns red with its reason line, held long enough to read | "This peer allows itself every private field. The canary is forwarded — and the receipt says so, with the rule that caused it. A link checker cannot produce this." |
| 1:36–1:50 | Denied origin: consent refused, everything after P1 marked skipped, never passed | "And when something cannot be checked, it is marked skipped, never passed. That distinction is the whole design." |
| 1:50–2:00 | Badge dropped into a mock directory card; receipt JSON beside a terminal `python3 -m notary.cli run …`; hold | "Any directory can require a receipt before listing. The same probes run from a command line." |

Production notes

* Start speaking at 0:02; end the spoken part by 1:55 and let the last frame hold.
* The strongest thirty seconds are 1:16–1:36. Do not rush them.
* Never show a live API key on screen. The demo needs none — and P6 is the proof.
* If the hosted site is not ready, record the local server and say nothing about hosting.
* Export H.264, 1080p, voice track at −16 LUFS, captions burned in (judges watch muted sometimes).

### 2:00–3:00 — optional appendix (not part of the submission cut)

| Time | Screen | Narration |
| --- | --- | --- |
| 2:00–2:18 | Terminal: `./demo.sh` → 149 tests, 12/12 replay, 7/7 live, `verified:` line | "The same repository proves itself: a hundred and forty-nine tests, twelve recorded peers replayed byte for byte, seven of seven against a live second origin." |
| 2:18–2:36 | `notary/probes.py` P5 and P6 beside the request log showing header names and digests only | "The private-context filter is deny-by-default, and the exchange log stores header names and body hashes — never a secret." |
| 2:36–2:52 | Receipt JSON with the signature, then `openssl` verifying the same bytes | "Ed25519 from RFC 8032, cross-checked against OpenSSL in both directions, so the receipt is not trust-me-bro cryptography." |
| 2:52–3:00 | Title card with the three-line gate: run → require verdict pass → call | "Gate a call in three lines: run the notary, require pass, then call the peer." |

---

## 4. Evidence behind every claim

Reproduce all of it with `./demo.sh` (or `./run_tests.sh`).

| Claim | Command | Result (latest run 2026-12-28 unless noted) |
| --- | --- | --- |
| 16 keyless offline checks | `python3 -m notary.cli evaluate` (or `./demo.sh --eval`) | `EVALUATION PASS` — 16/16 checks (2026-12-28) |
| 149 unit tests | `python3 -m unittest discover -s tests -t .` | `Ran 149 tests ... OK` (~42 s, 2026-12-28) |
| Official Stage 1 conformance (files + page) — live URL | `node conformance/check_site.mjs https://antjs2109-make.github.io/agent-notary/` | `PASS` on try 1, 8.0 s, no retry; `page.model` info (no key set) (2026-12-28, `verification/conformance-check-20261228.json`) |
| Official Stage 1 conformance — local | `node conformance/check_site.mjs http://127.0.0.1:8090/ --local-site` | `PASS` on try 1 (2026-12-28) |
| Twelve recorded peers, per-probe statuses | `python3 -m notary.cli replay` | `OK: 12/12 scenarios matched. 62 pass / 8 fail / 14 skip.` (site receipts: `replay --seed-file verification/keys/notary-2027-02.seed --kid notary-2027-02`) |
| Live check against a second origin | `python3 -m notary.cli run http://127.0.0.1:8081 --network menu --approve` | `verdict: pass (7 pass / 0 fail / 0 skip)` |
| Receipt verifies offline | `python3 -m notary.cli verify <receipt>` | `verified: http://127.0.0.1:8081 - verdict pass` |
| Replay is byte-stable | run `replay` twice, compare `verification/replay-report.json` | identical digests and signature bytes |
| Ed25519 matches a reference implementation | `tests/test_ed25519_openssl.py` | passes in both directions |
| No secret in the exchange log | `notary/transport.py` request log; asserted in `tests/test_probes.py` | header names and body digests only |

Generated artifacts: `verification/replay-report.md` (human-readable), `verification/replay-report.json`
(machine-readable), `site/receipts/*.json`, `site/badges/*.svg`, `site/demo/replay.json` (the page's
offline data).

---

## 5. Judge-facing screenshot list

| # | Screen | What it must show |
| --- | --- | --- |
| 1 | Home | URL field, the two published networks, "runtime ok", the spec/budget line |
| 2 | Consent + progress | The consent dialog naming origin, purpose and fields, with P1-P4 running behind it |
| 3 | Receipt + verify | Verdict, expiry, 24 h window, evidence digests, green "verified offline" note |
| 4 | A failure | P5 red on the allow-list peer, or P7 red on the denied origin, with the reason visible |

---

## 6. Submission checklist

- [x] Site served over HTTPS: https://antjs2109-make.github.io/agent-notary/ (GitHub Pages, 2026-12-28).
- [x] `curl -I https://antjs2109-make.github.io/agent-notary/agent-manifest.json` → `200` + `Access-Control-Allow-Origin: *`.
- [x] Official Stage 1 script passes on the deployed URL: `node conformance/check_site.mjs https://antjs2109-make.github.io/agent-notary/` → `PASS`, try 1, no retry
      (`page.model` info — no `CONFORMANCE_OTARI_API_KEY` was set).
- [x] Both networks resolve in the page (`runtime ok`), and one full run reaches a receipt.
- [x] `actions.json`, `links.json`, `.well-known/notary-keys.json` reachable on the deployed host.
- [x] `python3 -m notary.cli keygen --out site/.well-known --kid notary-2027-02` and re-issued demo
      receipts (`replay --seed-file verification/keys/notary-2027-02.seed --kid notary-2027-02`), so the deployed site does not sign with the public demo seed.
- [x] `verification/keys/*.seed` is not in the repository (`.gitignore` covers it; checked in the pushed tree).
- [ ] Video ≤ 2:00, public on YouTube, own voice, browser scene included.
- [ ] Four screenshots attached; English text in every field. (files ready in `docs/screenshots/`)
- [ ] Site stays reachable through 2027-01-18 17:00 PT (judging ends a week after the deadline).
- [x] Nothing in the copy claims a deployment, a user or a metric that does not exist yet.

---

## 7. Known limitations (stated, not hidden)

* **The probes need no model; the chat does.** The seven probes are deterministic checks and run without a model.
  Since 2026-12-23 the page also mounts a small BYOK chat (`site/chat.js`) that runs the published `notary`
  front agent's instructions on the visitor's own model and can call the two registered site actions
  (`copy_badge`, `save_receipt`). The chat cannot run P1–P7 itself yet — those run from the form or the CLI —
  and no receipt depends on the model.
* **Keys are the visitor's.** The chat asks for a provider key, keeps it in the tab's sessionStorage and sends it
  only to the provider's origin; without a key the chat says so and the probes still work. No publisher key exists
  anywhere in the repository.
* **CORS refusals are reported, not worked around.** A browser cannot probe across a refusing origin;
  the receipt says `skip` with the reason.
* **Signing key.** The deployed site publishes receipts signed with a real Ed25519 key generated by
  `keygen` (`notary-2027-02`); its seed stays in `verification/keys/` (git-ignored, never served).
  The offline `replay` default still uses the fixed public demo seed (`notary-2027-01`) so a clone
  reproduces byte-identical receipts on any machine.
* **P5 needs an invocation endpoint on the peer.** The minimum profile does not require one, so a
  browser-only peer gets `skip` rather than a guessed pass.
* **Deployed 2026-12-28** at https://antjs2109-make.github.io/agent-notary/ (GitHub Pages); keep it up
  through 2027-01-18 17:00 PT. The only remaining user step is the ≤ 2:00 video (own voice) and the
  Devpost submit.

---

## 8. Repository map

```
agent-notary/  (repository root)
├─ README.md                 long-form technical readme (English)
├─ DEVPOST_SUBMISSION.md     this file
├─ Dockerfile                one container, stdlib python, serves the site
├─ docker-compose.yml        site + demo peer, two origins
├─ .dockerignore             small build context, no .env, no signing seeds
├─ demo.sh                   one command: tests, replay, both servers, live check (`--eval` = 30 s offline)
├─ .env.example              every knob, with the secret-handling contract
├─ run_tests.sh              tests + replay + live check (no server left running)
├─ notary/                   probe engine, receipt, workflow, CLI
├─ site/                     the agent site (publishable as is)
├─ peer-demo/                second origin used by the live check
├─ tools/serve.py            CORS static server + invocation endpoint + MCP tools
├─ fixtures/                 twelve recorded peers + scenarios.json
├─ tests/                    149 unit tests
├─ verification/             generated replay report + demo signing seed (git-ignored)
└─ docs/                     architecture notes + diagram (architecture.svg/.png), SUBMISSION_FINAL.md
                             (final copy-paste pack), DEMO_VIDEO_SCRIPT.md (≤ 2:00 script), screenshots/
```

License: MIT. Third-party code: none.
