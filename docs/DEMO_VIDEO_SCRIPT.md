# Agent Notary — demo video script (≤ 2:00)

**Open Agentic Web Challenge (Cognizant)** · submission closes **2027-01-12 01:00 KST** (2027-01-11 08:00 PT).

This is the shooting script for the one video the Devpost submission needs. The rule is hard:
**the video must be two minutes or less (≤ 2:00), show the project running in a browser, and be the
entrant explaining it in their own voice.** Anything past 2:00 is not judged. The last spoken word is
at **1:56**; the final frame holds to **1:58**.

| Rule (Official Rules §4 / FAQ) | How this script meets it |
| --- | --- |
| ≤ 2:00 total | submission cut = **1:58** (verified with `ffprobe` before upload) |
| Entrant explains it | **your own voice**, no synthetic narration, no on-screen text-only walkthrough |
| Project running in a browser | every scene is the real page at 1920×1080, address bar visible |
| No unlicensed music / third-party marks | none — no music bed, no logos other than Agent Notary's own mark |
| English | narration and burned-in captions in English |

---

## 1. Before recording (5 minutes)

1. Serve the site locally (no key, no network needed — the recorded peers are in the page):
   ```shell
   python3 tools/serve.py --root site --port 8080
   ```
   or use the deployed HTTPS URL: **https://antjs2109-make.github.io/agent-notary/** (the same page; the recorded peers are in the page).
2. Open **Chrome**, one window, one tab per scene. **Browser zoom 110 %.** Bookmark bar hidden,
   notifications off, OS Do Not Disturb on. Address bar visible (do not crop it out).
3. Fresh profile or clear `localStorage` so "Receipts kept in this browser" starts empty and the
   consent dialog appears on every origin.
4. Close the BYOK chat panel's key field without typing anything. **Never type or show an API key**
   — the demo needs none, and probe P6 is the proof.
5. Prepare a second window: a simple mock "directory listing" card (any plain HTML page with one
   peer row) where the `badges/good-peer.svg` badge is dropped in at 1:48.
6. Prepare a terminal at 18 pt monospace, font white on black, sitting at the repository root.
7. Record at **1920×1080, 30 fps**. Use a screen recorder that captures system audio + microphone.

---

## 2. The submission cut — 1:58

Narration is written for **~140–150 words per minute**. Do not read the table; say the lines.
Captions in the right column are burned in (judges sometimes watch muted).

| Time | Screen — what you do | Narration (your own voice) | Burned-in caption |
| --- | --- | --- | --- |
| **0:00–0:08** | Title card: the spec line *"a caller can locate and validate a peer without a central registry"* on the left, a bare directory list on the right. | "The agentic web can find other agents — but nothing tells you whether their network actually works." | The agentic web can find other agents.<br>It cannot yet check them. |
| **0:08–0:20** | Agent Notary home: header pills (`MVP profile 0.3` · `runtime ok · 2 networks · front "notary" · depth 1`), the hero, the URL field, the recorded-peer chips. | "So I built Agent Notary: a conforming agent site that checks another agent site, right here in my browser, before I call it." | Agent Notary — a conforming agent site that checks another agent site |
| **0:20–0:34** | Click the `good-peer` chip → **Run checks** → the consent dialog opens on top. Pause on it; point at Origin, Purpose, Sends. | "It names the origin, the purpose and the fields it will send — and asks for consent before anything leaves the page." | Consent is asked first: origin · purpose · fields |
| **0:34–0:58** | Click **Allow and run checks**. Probe list fills: P1–P4 PASS, P5 PASS (canary withheld), P6 PASS (zero credential headers), P7 PASS. Let the progress bar and the `remote calls 6/6 · agent calls 12/12` budget strip show. | "Seven bounded probes: manifest, network resolution, invocation schemas, browser load, private context, key isolation, and fail-closed behaviour. Each one records an evidence digest and a duration." | P1 manifest · P2 network · P3 schemas · P4 browser load<br>P5 private context · P6 key isolation · P7 fail closed |
| **0:58–1:14** | Receipt card (**Verified**, 7 pass / 0 fail / 0 skip, issued + expires 24 h, receipt digest). Click **Verify this receipt**; the note turns green: *"Signature valid with key notary-2027-02. The receipt has not been modified since it was signed."* Hold 2 s on the green line. | "The result is a signed Ed25519 receipt, valid for twenty-four hours, that anyone can verify offline against a published key. No registry, no account." | Ed25519 signature · 24 h expiry · offline verify |
| **1:14–1:34** | Reload → click `wildcard-peer` → **Run checks** → **Allow and run checks**. P5 turns **red**: *"private_context_leaked: the peer allow-lists *, so a private value was forwarded to the peer."* Hold the red reason line long enough to read; then scroll to the receipt card (**Checks failed**). | "When a peer allows itself every private field, the canary I attach is forwarded — and the receipt says exactly which rule caused it. A link checker cannot produce that." | P5 FAIL — the peer allow-lists * → canary forwarded |
| **1:34–1:48** | Reload → click `cors-denied` → **Run checks** → **Allow and run checks**. P1 turns **red** (the origin refuses cross-origin reads), P2–P6 are marked **SKIP**, never PASS. Scroll to the receipt card: **Checks failed**. | "And when something cannot be checked, it is marked skipped, never passed. That distinction is the whole design." | skip is never a pass.<br>pass_with_skips is not pass. |
| **1:48–1:56** | The badge `badges/good-peer.svg` dropped into the mock directory card, receipt JSON beside it; cut to terminal: `python3 -m notary.cli run http://127.0.0.1:8081 --network menu --approve` → `verdict: pass (7 pass / 0 fail / 0 skip)`. | "Any directory can require a receipt before listing — and the same probes run from a single command." | Same probes from a CLI · gate: verdict == pass → call |
| **1:56–1:58** | Title card: **Agent Notary — verification as a first-class artifact**. Hold, silence. | *(silence)* | Agent Notary — verification as a first-class artifact |

**Total: 1:58. Spoken part ends at 1:56.**

---

## 3. Optional appendix — 2:00–3:00 (do NOT include in the submission cut)

Keep it as a separate upload / unlisted clip linked in the Devpost text if you want. It is **not**
part of the judged video.

| Time | Screen | Narration |
| --- | --- | --- |
| 2:00–2:20 | Terminal: `./demo.sh --eval` → `16/16 checks… EVALUATION PASS` in ~7 s. | "The repository proves itself offline: sixteen keyless checks in seven seconds." |
| 2:20–2:40 | `python3 -m unittest discover -s tests -t .` → `Ran 149 tests … OK`; `python3 -m notary.cli replay` → `12/12 scenarios matched`. | "A hundred and forty-nine tests, and twelve recorded peers replayed byte for byte." |
| 2:40–3:00 | `notary/probes.py` P5/P6 beside the exchange log (header names + digests only). | "The exchange log stores header names and body hashes — never a secret." |

---

## 4. Edit and upload checklist

- [ ] Trim to **≤ 1:58**; confirm with `ffprobe -v error -show_entries format=duration -of csv=p=0 demo.mp4` → e.g. `118.4`.
- [ ] Export H.264 (`.mp4`), 1920×1080, 30 fps, AAC audio 48 kHz, stereo, voice around **−16 LUFS**.
- [ ] Burn in the captions above (English). Check they never cover the probe status or the verify note.
- [ ] Watch once muted: the story must still read from the screen alone.
- [ ] Confirm no API key, no email address, no name, no browser tabs with private information are visible.
- [ ] Confirm the browser address bar is visible in every live scene.
- [ ] Upload to **YouTube**, visibility **Public** (not unlisted). Title: `Agent Notary — conformance checks and signed receipts for agentic websites (Open Agentic Web Challenge)`. Description: 2 lines on what it is + `http://` or `https://` live site URL. No third-party music.
- [ ] Wait for processing, copy the public URL into `DEVPOST_SUBMISSION.md` (§ table) and the Devpost "Video demo link" field.
- [ ] Re-watch from the YouTube link once to confirm it plays publicly in an incognito window.

---

## 5. One-take cue card (print / phone)

1. `0:00` — "The agentic web can find other agents — but nothing tells you whether their network actually works."
2. `0:08` — "So I built Agent Notary: a conforming agent site that checks another agent site, right here in my browser, before I call it."
3. `0:20` — click **good-peer** → **Run checks** → "It names the origin, the purpose and the fields it will send — and asks for consent before anything leaves the page."
4. `0:34` — **Allow** → "Seven bounded probes: manifest, network resolution, invocation schemas, browser load, private context, key isolation, and fail-closed behaviour. Each one records an evidence digest and a duration."
5. `0:58` — **Verify this receipt** → "The result is a signed Ed25519 receipt, valid for twenty-four hours, that anyone can verify offline against a published key. No registry, no account."
6. `1:14` — reload → **wildcard-peer** → **Run checks** → **Allow** → "When a peer allows itself every private field, the canary I attach is forwarded — and the receipt says exactly which rule caused it. A link checker cannot produce that."
7. `1:34` — reload → **cors-denied** → **Run checks** → **Allow** → "And when something cannot be checked, it is marked skipped, never passed. That distinction is the whole design."
8. `1:48` — badge card → terminal `notary.cli run …` → "Any directory can require a receipt before listing — and the same probes run from a single command."
9. `1:56` — title card, silence. **Stop.**
