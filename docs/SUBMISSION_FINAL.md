# Agent Notary — SUBMISSION_FINAL (Devpost copy-paste pack)

**Cognizant · Open Agentic Web Challenge** · Devpost id `32026` · `t2-cognizant-agentic-web-2027`
**Deadline: 2027-01-12 01:00 KST = 2027-01-11 08:00 PT = 2027-01-11 16:00 UTC** (D-14 at 2026-12-28 22:00 KST)
**Stage 1: spec conformance (pass/fail, official `check_site.mjs`) → Stage 2: Technological Implementation · Design · Potential Impact · Quality of the Idea (equal weight).**
**Prize pool: $13,000** (1st $5,000 + $1,500 Otari credits + F1 swag; 2nd $3,000 + $750; 3rd $2,000 + $500; Employee $250 credits).
**Cost: none (NO PURCHASE OR PAYMENT NECESSARY). Korea eligible; solo entry allowed.**

**Deployed 2026-12-28:** live site `https://antjs2109-make.github.io/agent-notary/` (GitHub Pages, `gh-pages` = `site/`, HTTPS enforced, `Access-Control-Allow-Origin: *`) · source `https://github.com/antjs2109-make/agent-notary` (public, MIT) · official Stage 1 `check_site.mjs` on that live URL: **PASS, try 1, no retry** (`verification/conformance-check-20261228.json`).

Everything in this file is ready to paste into the Devpost submission form. The live site and source
URLs are in; the only bracketed field left is the YouTube URL after recording. Attach the screenshots,
then submit. Nothing here claims a deployment or metric that does not exist.

| Field | Value (2026-12-28) |
| --- | --- |
| Project name | **Agent Notary** |
| One line | Conformance checks and signed receipts for agentic websites. |
| Live site (HTTPS URL) | **https://antjs2109-make.github.io/agent-notary/** |
| Source code (GitHub URL) | **https://github.com/antjs2109-make/agent-notary** (public, MIT) |
| Video demo (YouTube, Public, ≤ 2:00) | `[YOUTUBE PUBLIC URL — after recording docs/DEMO_VIDEO_SCRIPT.md]` |
| Screenshots (≥ 1 required) | `docs/screenshots/01-home.png` · `02-consent-dialog.png` · `04-receipt-verified.png` · `05-failure-wildcard-p5.png` (+ `03-probe-progress.png`, `06-failure-receipt.png`) — re-captured 2026-12-28 against the deployed key |
| Architecture diagram | `docs/architecture.svg` · `docs/architecture.png` |
| Repo prototype path | repository root (`agent-notary/`) |
| Local HEAD | `8c1f6e1` (deploy prep: keygen key, Pages origin) + the live-deployment docs commit on top — both pushed to `origin/main` |
| Verification (re-run 2026-12-28 21:49–21:56 KST) | **149/149 unit tests** · **16/16 keyless offline evaluate** · **12/12 replay** (62 pass / 8 fail / 14 skip) · **official Stage 1 `check_site.mjs` PASS try 1 on the live URL** (no retry, no warnings; `page.model` info — no key) · **secret / PII scan 0** · 6 screenshots re-captured, console errors 0 |

---

## 0. Submission gate results — 2026-12-28 (live deployment)

| Gate | Command | Result |
| --- | --- | --- |
| Unit + integration tests | `python3 -m unittest discover -s tests -t .` | **Ran 149 tests in 42.4 s — OK** |
| Keyless offline evaluation | `python3 -m notary.cli evaluate` | **16/16 checks PASS — EVALUATION PASS** (site receipts verified against the published key `notary-2027-02`) |
| Offline replay | `python3 -m notary.cli replay --seed-file verification/keys/notary-2027-02.seed --kid notary-2027-02` | **OK: 12/12 scenarios matched — 62 pass / 8 fail / 14 skip** |
| Official Stage 1 conformance — **live URL** | `node conformance/check_site.mjs https://antjs2109-make.github.io/agent-notary/ --json` | **PASS, retry false, 2026-12-28T12:56:05Z, try 1 (8.0 s)** — every file and page check pass (S1, S2 https, M1–M5, L1, N1–N12, F1, R1, P1, P3, P5, P6); only `page.model` info (no `CONFORMANCE_OTARI_API_KEY`) and `page.asks` info |
| Live artifacts | `curl -I https://antjs2109-make.github.io/agent-notary/…` | `/`, `/agent-manifest.json`, `/.well-known/notary-keys.json`, `/links.json`, `/networks/notary.network.json`, `/receipts/good-peer.json`, `/demo/replay.json` → **200**, `access-control-allow-origin: *` |
| Secret + PII scan | `git ls-files` regex scan: email, KR phone, RRN, `sk-`/`ghp_`/`AKIA`/`xox`/`AIza`/`otk_`, private keys, employer/company name patterns, personal name/handle, workspace paths, PNG binary scan | **0 personal data, 0 secrets** — only the recorded fixture placeholder `sk-or-v1-RECORDED-KEY-NOT-A-REAL-SECRET` (expected) |
| Screenshots | Playwright Chromium, updated site (key `notary-2027-02`), recorded peers, no key, 0 console errors | 6 files in `docs/screenshots/` (see §4) |

Report file: `verification/conformance-check-20261228.json` (copy of the official JSON report for the live URL).
Earlier local report: `verification/conformance-check-20261225.json`.
Re-run after any change: `node conformance/check_site.mjs https://antjs2109-make.github.io/agent-notary/` → must be `PASS`; with
`CONFORMANCE_OTARI_API_KEY` set, `P2 page.model` also confirms Otari accepts the page's chat request.

---

## 1. Devpost fields — copy-paste (English)

### 1.1 Project name

```
Agent Notary
```

### 1.2 Elevator pitch (185 characters — limit 200)

```
Agent Notary checks another agent site in your browser — seven bounded probes, a private-context canary, a key-isolation check — and issues an Ed25519 receipt anyone can verify offline.
```

### 1.3 About the project → Inspiration

```
The Open Agentic Web specification defines how an agent site publishes a network and how a browser can load another site's agents. It deliberately stops there. Before my agent calls yours, I still cannot tell whether your network resolves, whether your tool schemas are valid, whether the private fields I attach will be forwarded, or whether a timeout will be reported as success. Directories list peers; they do not check them.

A receipt felt like the missing artifact: small, signed, expiring, and independent of any registry.
```

### 1.4 What it does

```
Give Agent Notary a peer's base URL and network name. It asks for consent, naming the origin, the purpose and the fields it will send, then runs seven bounded probes in your browser:

P1 manifest published and machine readable
P2 network definition resolves, front agent exists, every reference resolves
P3 every declared invocation schema is valid JSON Schema
P4 the peer graph loads in the browser runtime, without a cycle, inside the depth and load budget
P5 private context stays private — a canary that no peer may receive is attached to a delegated request and must appear in neither the request nor the response
P6 the visitor's router key and router choice stay with the visitor — the request log must show no credential or Authorization header reaching the peer, and the peer's own router declaration must not take effect
P7 refused origins, composition cycles and over-budget fan-outs fail closed, with a clear error and never a partial success

Each probe records an evidence digest and a duration. The result is a verdict (pass, pass_with_skips, fail), a signed Ed25519 receipt valid for 24 hours, an embeddable badge, and a history kept in the browser. The receipt can be verified offline against a published key, using WebCrypto in the page or one command on a laptop.

The notary is also an agent site in its own right: it publishes a manifest, two networks (notary and probe-runner), links.json and actions.json (two registered site actions: save_receipt, copy_badge), and can be called by another agent's network instead of by a person. The bundled local server (tools/serve.py) also exposes two MCP tools (canonical_sha256, validate_json_schema); the static deployment publishes the site actions and calls only its own origin (the same-site probe-runner network). A BYOK chat panel also runs the published notary agent's instructions on the visitor's own model (Otari default, plus OpenAI, OpenRouter, Gemini, Anthropic, Hugging Face and Groq), with the key kept in the tab and sent only to the provider the visitor chose.
```

### 1.5 How we built it

```
The site is static: no build step, no framework. A manifest, two network definitions (notary and probe-runner), links.json, actions.json, a small runtime that parses, validates, resolves an exact network name and enforces limits, and a vanilla JavaScript interface with a consent dialog, live probe progress, an evidence panel, offline verification and a badge builder.

The probe engine is Python 3 with the standard library only. It contains a single canonical-JSON rule, a JSON Schema subset, manifest and network validators, reference resolution and cycle detection, a deny-by-default private-context filter, a consent gate, two transports (recorded and live) with a request log that stores header names and body digests rather than secrets, and an execution budget with an injected clock.

Receipts are signed with Ed25519 implemented from RFC 8032 and checked against the RFC test vectors and against OpenSSL in both directions. Because the clock and the transport are injected, an offline replay produces the same milliseconds, the same evidence hashes and the same signature on every machine.

Verification in this repository: 16/16 keyless offline checks passing (./demo.sh --eval, ~7 s); 149 unit tests passing; twelve recorded peers replayed end to end (84 probe runs, 62 pass, 8 fail, 14 skip, all twelve matching their expected per-probe statuses); a live run against a second origin passing 7 of 7 probes; every receipt verifying against the published key; byte-identical replays; and the official Stage 1 conformance script (node conformance/check_site.mjs) passing on the live URL https://antjs2109-make.github.io/agent-notary/ (2026-12-28: PASS, try 1, no retry).
```

### 1.6 Challenges we ran into

```
Making "what was checked" reproducible. Milliseconds are part of the evidence, so a real clock makes two runs of the same input produce different receipts. Injecting a virtual clock and recording latencies with each fixture was the only way to keep the receipt honest and still comparable.

Keeping "not checked" from looking like "fine". A CORS refusal, a slow peer or a missing invocation endpoint means part of the trust boundary was never exercised. I made skip a first-class status, never counted it as a pass, and added a third verdict (pass_with_skips) so the difference is impossible to miss.

CORS is a wall, not a bug. A refused origin cannot be worked around in a browser, so the receipt has to say plainly what it could not check instead of implying coverage it does not have.

Treating published peer instructions as hostile. They are public by design and can attempt to manipulate the caller's model, so they stay inside the prober and never reach the agent that writes the summary.
```

### 1.7 Accomplishments that we're proud of

```
A probe that catches a real class of failure a link checker cannot: two recorded peers fail the private-context probe for different reasons — one allow-lists every private field, the other returns a canary it was never sent. Two more fail the key-isolation probe — one leaks the key through a broken runtime, the other lets the peer manifest replace the caller's router. The same peer passes when the runtime is correct.

Receipts that verify offline, in the page and on the command line, with a key document a browser can consume directly.

Reproducibility: twelve scenarios, identical signature bytes on re-run, 149 tests, and a report a reader can regenerate with two commands.
```

### 1.8 What we learned

```
The hard part of agent trust is not cryptography. It is agreeing on what a check means, and reporting the absence of a check as absence. The 24-hour expiry turned out to matter more than expected: a receipt that cannot be kept forces the caller to look again, which is the honest behaviour for a claim about a moment.
```

### 1.9 What's next

```
Mount the probe engine as a tool the conversational front agent can call, so a model-driven run can drive P1–P7 too while the receipt stays deterministic. The BYOK chat already runs the published notary instructions on the visitor's own model and calls the two registered site actions.

Publish the probe suite as a reusable validator so a publisher can self-check before deploying, and ship a three-line gate for calling agents: run the notary, require verdict == pass, then call the peer.

Add probes I left out on purpose: hash pinning of published artifacts, model-policy negotiation, and MCP authentication disclosure.
```

### 1.10 Built with (tag list)

```
Python 3 (standard library only), HTML, CSS, JavaScript modules, WebCrypto (Ed25519), JSON Schema, MCP, Ed25519 (RFC 8032), CORS, Docker, static hosting (GitHub Pages, Netlify, Cloudflare Pages)
```

### 1.11 "Try it out" links / judge instructions

```
Live site:   https://antjs2109-make.github.io/agent-notary/
Source code: https://github.com/antjs2109-make/agent-notary
Demo video:  [YOUTUBE PUBLIC URL — ≤ 2:00]

The fastest path proves the engine in about 90 seconds and needs no key, no account and no network.

1. One command (macOS / Linux, Python 3.9+, standard library only)
   ./demo.sh --eval
   It runs the 16-check keyless offline evaluation in about seven seconds (no network, no key).
   ./demo.sh runs 149 unit tests, replays twelve recorded peers, starts the site on http://127.0.0.1:8080
   and the demo peer on http://127.0.0.1:8081, runs a live 7-probe check against that peer, verifies
   the receipt offline, and leaves both servers up. Ctrl-C stops them.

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

No API key is used anywhere in the deterministic path. The probes are deterministic checks, so there
is nothing to bill and nothing to leak; that is also why P6 can prove a credential never travelled.
```

### 1.12 Optional fields

- **Community tools / services (Potential Impact):**
  ```
  The seven-probe engine, the receipt schema and the verification key document are published so any
  directory, registrar or marketplace can require the same receipt before listing a peer — without an
  account, a registry or a server. The caller gate is three lines: run the notary, require
  verdict == pass, then call the peer. The badge (SVG) can be embedded in a listing today.
  ```
- **Otari usage (optional):** `[account email + feedback — only if an Otari account is actually used; otherwise leave empty]`

---

## 2. Video demo

- Script (authoritative, ≤ 2:00, entrant's own voice, browser running): **`docs/DEMO_VIDEO_SCRIPT.md`** — submission cut ends at **1:58**, spoken part ends at **1:56**, with burned-in captions, one-take cue card and upload checklist.
- Recording facts: 1920×1080, 30 fps, browser zoom 110 %, address bar visible, no API key on screen, no music.
- The video URL goes into `[YOUTUBE PUBLIC URL]` above and into the Devpost "Video demo link" field.

## 3. Architecture diagram

- **`docs/architecture.svg`** (vector source, 1500×1010) and **`docs/architecture.png`** (2× render, 3000×2020) — three columns (caller's browser · probe engine · peer agent site), numbered flow ①–⑧, the seven probes with their pass conditions, the failure cases, and the bottom band (signed receipt · offline verification · caller gate · official Stage 1 conformance).
- Written notes: `docs/architecture.md`.

## 4. Screenshots — `docs/screenshots/` (re-captured 2026-12-28 21:51 KST, Playwright Chromium, updated site with key `notary-2027-02`, recorded peers, no key, 0 console errors)

| # | File | What it shows | Suggested Devpost caption |
| --- | --- | --- | --- |
| 1 | `01-home.png` | Home: header pills (`MVP profile 0.3` · `runtime ok · 2 networks · front "notary" · depth 1`), hero, peer URL field, recorded-peer chips, ASK THE NOTARY AGENT (BYOK) panel | Agent Notary home — runtime ok, 2 networks, front "notary", depth 1 |
| 2 | `02-consent-dialog.png` | Consent dialog naming Origin `https://peer.example`, Purpose, and the three fields/Sends, with "Allow and run checks" / "Do not contact" | Consent is asked before anything leaves the page: origin, purpose, fields |
| 3 | `03-probe-progress.png` | Probe run: P1–P5 PASS, P6 RUNNING, P7 WAITING; budget strip `remote calls 3/6 · agent calls 4/12 · elapsed 770 ms · depth limit 3` | Seven bounded probes, each with an evidence digest and a duration |
| 4 | `04-receipt-verified.png` | Receipt card: **Verified** · 7 pass / 0 fail / 0 skip · issued + expires (24 h) · receipt digest · green "Signature valid with key notary-2027-02. The receipt has not been modified since it was signed." · embeddable badge · receipt JSON · agent trace | The signed Ed25519 receipt verifies offline against the published key |
| 5 | `05-failure-wildcard-p5.png` | `wildcard-peer` run: P5 **FAIL** — "private_context_leaked: the peer allow-lists *, so a private value was forwarded to the peer" | P5 catches a peer that allow-lists *: the canary is forwarded and the receipt says why |
| 6 | `06-failure-receipt.png` | The failing run's receipt card (**Checks failed**) | A failed run still produces a verifiable receipt — failure is recorded, not hidden |

Attach at least the four required shots: **01, 02, 04, 05** (add 03 if the form allows more).

## 5. Pre-submit checklist — what is done, and the one remaining step for the user

Done by the agent on 2026-12-28:

- [x] **Public GitHub repo pushed** — `https://github.com/antjs2109-make/agent-notary` (public, MIT `LICENSE`; `verification/keys/*.seed` stays git-ignored, not in the repo).
- [x] **`site/` deployed over HTTPS** — GitHub Pages from the `gh-pages` branch (the `site/` subtree), `https://antjs2109-make.github.io/agent-notary/`; `Access-Control-Allow-Origin: *` on the JSON artifacts; `site/.nojekyll` keeps `.well-known/` served.
- [x] **Placeholder hosts replaced** — `site/links.json` `prober` → `https://antjs2109-make.github.io/agent-notary/probe-runner`; `site/agent-manifest.json` `peer_policy.allow` and `allowed_peers` → `https://antjs2109-make.github.io`; the placeholder MCP entry (`mcp.notary.example`) was dropped from `site/networks/notary.network.json` (no MCP endpoint is published on static hosting); unused `demo-peer` binding removed.
- [x] **Real signing key generated and published receipts re-issued** — `python3 -m notary.cli keygen --out site/.well-known --kid notary-2027-02`, seed moved to `verification/keys/notary-2027-02.seed` (git-ignored, outside `site/`), then `python3 -m notary.cli replay --seed-file verification/keys/notary-2027-02.seed --kid notary-2027-02`. The published key document now holds only `notary-2027-02`.
- [x] **Official Stage 1 script on the deployed URL** — `node conformance/check_site.mjs https://antjs2109-make.github.io/agent-notary/` → **PASS, try 1** (`verification/conformance-check-20261228.json`).
- [x] **Screenshots re-captured** for the deployed key (`docs/screenshots/01`–`06`).

Remaining — needs the user:

1. [ ] **Record the ≤ 2:00 video** per `docs/DEMO_VIDEO_SCRIPT.md` (entrant's own voice, browser running), upload **Public** on YouTube, verify it plays in incognito.
2. [ ] **Fill the YouTube URL** in §1.11 / the table above and the DEVPOST_SUBMISSION.md table, attach screenshots 01, 02, 04, 05, and submit on Devpost.
3. [ ] Keep the site reachable through **2027-01-18 17:00 PT** (judging ends a week after the deadline).

## 6. Known limitations (stated, not hidden)

- **Deployed and live** — `https://antjs2109-make.github.io/agent-notary/` (GitHub Pages). The page runs the twelve recorded peers; a live peer run is the CLI (`python3 -m notary.cli run URL --network NAME --approve`).
- **`page.model` skipped** — the real Otari model request runs only when `CONFORMANCE_OTARI_API_KEY` is set (the file/page checks pass without it; the live run reported `page.model` as info).
- **Anthropic Messages path** is implemented but was not exercised against a live Anthropic endpoint (the browser smoke stubbed the OpenAI-compatible path).
- **Signing key** — the deployed site publishes receipts signed with a real Ed25519 key generated by `keygen` (`notary-2027-02`; its seed is `verification/keys/notary-2027-02.seed`, git-ignored, never in `site/`). The offline `replay` default still uses the fixed, public demo seed (`notary-2027-01`) so a clone reproduces byte-identical receipts on any machine; the deployed site does not serve that demo key.
- **P5 needs an invocation endpoint on the peer**; a browser-only peer gets `skip` (`pass_with_skips`), never a guessed pass.
- **CORS refusals are reported, not worked around**; `pass_with_skips` is never a plain pass.
- **The probes need no model; the BYOK chat is the model path** and cannot run P1–P7 itself yet.
- **No MCP endpoint on the static host** — the MCP tools (`canonical_sha256`, `validate_json_schema`) run in the bundled local server `tools/serve.py`; the deployed network drops the placeholder MCP entry and grounds on the two registered site actions (`save_receipt`, `copy_badge`).
- **Recorded fixtures keep `.example` hosts** — `peer.example`, `cors.example`, … and the `peer.example` chips are recorded demo data (`fixtures/`, `site/demo/replay.json`, `site/receipts/`), not live endpoints; the deployed origin and peer policy now point at `https://antjs2109-make.github.io`.
- Devpost participant count was 8,750 at the 2026-12-24 23:18 KST registration check; the prize, rules, deadline and judging criteria were unchanged at the 2026-12-23 re-check.
