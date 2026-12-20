# Two-minute demo script

Rules that shape this script: the video must be **under two minutes**, must show the project **running in a browser**,
and must be the entrant explaining the project. The challenge FAQ (24 Nov 2026) says a voiceover tool is acceptable;
the official rules say the entrant must explain it, so the safe choice is the entrant's own voice. No music, no third
party marks.

Record at 1920×1080, browser zoom 110 %, notifications off, one tab per scene.

| Time | Screen | Narration |
| --- | --- | --- |
| 0:00–0:12 | The spec line "a caller can locate and validate a peer without a central registry" next to any directory listing page | "The agentic web can find other agents. It cannot yet check them. A directory lists a peer; nothing tells you whether its network actually runs." |
| 0:12–0:26 | Agent Notary home, URL field, then the consent dialog opening on top | "Agent Notary is an agent site that checks another agent site — in my browser, with my consent, before I call it." |
| 0:26–0:48 | Probe list filling in: P1, P2, P3, P4 pass; P5 shows the canary withheld; P6 shows zero credential headers | "Seven bounded checks: manifest, network resolution, invocation schemas, browser load, private context, key isolation, and fail-closed behaviour. Each one records an evidence digest." |
| 0:48–1:04 | Receipt card; press "Verify this receipt"; the note turns green | "The result is a signed receipt, valid for 24 hours, verifiable offline against a published key. No registry, no account." |
| 1:04–1:22 | A failing scenario: the peer that allow-lists every private field, P5 turns red with the reason | "When a peer allows itself every private field, the canary is forwarded — and the receipt says so, with the rule that caused it." |
| 1:22–1:40 | The denied-origin scenario: consent refused, or the origin refuses; everything after P1 is skipped, not passed | "And when something cannot be checked, it is marked skipped, never passed. That distinction is the whole design." |
| 1:40–1:55 | Badge drop into a mock directory card; receipt JSON next to it; terminal `python3 -m notary.cli run …` | "Any directory can require a receipt before listing, and the same checks run from a command line against a live site." |
| 1:55–2:00 | Title card: Agent Notary — verification as a first-class artifact | Silence, or "Thank you." |

## Production notes

* End the spoken part by 1:55; the last card can hold for a second.
* The strongest scene is the private-context failure, because it is something a link checker cannot produce. Show the
  red reason line long enough to read.
* Do not show a live API key. The demo needs none, and the receipt proves that a key would not travel to a peer.
* If the hosted site is not ready, record the local server (`python3 tools/serve.py --root site --port 8080`) and
  mention nothing about hosting; the rules ask for the project running in a browser, which this is.
* Keep the browser's address bar visible: judges should see that this is an ordinary web page.
