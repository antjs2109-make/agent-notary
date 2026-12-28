# Agent Notary - offline replay report

- Spec: `worldwide-agentic-web-mvp/0.3`
- Issuer: `agent-notary/1.0`
- Generated (fixed clock): 2027-01-05T12:00:00Z
- Signing key: `notary-2027-02` (deployment key generated with keygen; seed kept out of the repository)

| Scenario | Verdict | P1 | P2 | P3 | P4 | P5 | P6 | P7 | Match |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| good-peer | pass | pass | pass | pass | pass | pass | pass | pass | yes |
| cors-denied | fail | fail | skip | skip | skip | skip | skip | pass | yes |
| invalid-network | fail | pass | fail | skip | skip | skip | skip | pass | yes |
| slow-peer | fail | pass | pass | pass | fail | skip | skip | pass | yes |
| wildcard-peer | fail | pass | pass | pass | pass | fail | pass | pass | yes |
| fabricated-canary | fail | pass | pass | pass | pass | fail | pass | pass | yes |
| key-leak | fail | pass | pass | pass | pass | pass | fail | pass | yes |
| router-override | fail | pass | pass | pass | pass | pass | fail | pass | yes |
| router-hijack | pass | pass | pass | pass | pass | pass | pass | pass | yes |
| cycle-peer | fail | pass | pass | pass | fail | skip | skip | pass | yes |
| fanout-peer | pass | pass | pass | pass | pass | pass | pass | pass | yes |
| browser-only | pass_with_skips | pass | pass | pass | pass | skip | pass | pass | yes |

Scenarios: 12 (12 as expected, 0 unexpected). Probe results: 62 pass, 8 fail, 14 skip across 84 checks.

A `skip` is never counted as a pass; the verdict `pass_with_skips` marks a run where every executed check passed.
