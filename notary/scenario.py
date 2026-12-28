"""Offline scenario replay.

The prototype ships recorded peers (``fixtures/``) and a scenario table. Replay
runs the real probe code, the real workflow and the real signature against those
recordings and checks each run against its expected verdict and per-probe
statuses. It is the evidence that the checks behave as advertised without a
network, and it is what the browser demo plays back.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import ISSUER, SPEC
from .budget import Limits, VirtualClock
from .consent import scripted_responder
from .probes import CallerConfig
from .receipt import iso_from_ms, keys_document, ms_from_iso
from .transport import FileTransport
from .workflow import NotaryWorkflow, Outcome

__all__ = [
    "DEMO_SEED",
    "ISSUED_MS",
    "KID",
    "DEFAULT_FIXTURES",
    "DEFAULT_SCENARIOS",
    "ScenarioRun",
    "demo_seed",
    "load_scenarios",
    "run_scenario",
    "replay_all",
    "report_markdown",
]

KID = "notary-2027-01"
ISSUED_MS = ms_from_iso("2027-01-05T12:00:00Z")
DEFAULT_FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
DEFAULT_SCENARIOS = DEFAULT_FIXTURES / "scenarios.json"


def demo_seed() -> bytes:
    """A fixed, public demo key. Never use this for a deployed notary."""
    return hashlib.sha256(b"agent-notary demo signing key v1 (public, do not use in production)").digest()


DEMO_SEED = demo_seed()


@dataclass
class ScenarioRun:
    id: str
    note: str
    outcome: Outcome
    expected: dict
    ok: bool
    diff: dict

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "note": self.note,
            "ok": self.ok,
            "expected": self.expected,
            "actual": {"verdict": self.outcome.verdict, "statuses": self.outcome.statuses()},
            "diff": self.diff,
            **self.outcome.as_dict(),
        }


def load_scenarios(path: str | Path = DEFAULT_SCENARIOS) -> dict:
    return json.loads(Path(path).read_text("utf-8"))


def run_scenario(
    scenario: dict,
    *,
    fixtures_root: str | Path = DEFAULT_FIXTURES,
    seed: bytes = DEMO_SEED,
    kid: str = KID,
    issued_ms: int = ISSUED_MS,
    limits: Limits | None = None,
) -> Outcome:
    fixtures_root = Path(fixtures_root)
    limits = limits or Limits()
    clock = VirtualClock(issued_ms)

    router = scenario.get("router", "https://router.example/v1")
    router_override = scenario.get("router_override")
    credential = scenario.get("credential")

    def factory(**kwargs: Any) -> FileTransport:
        deny = list(scenario.get("deny_origins", [])) + list(kwargs.pop("deny_origins", []))
        return FileTransport(
            fixtures_root,
            router_url_value=router_override or router,
            credential=credential,
            inject_credential_into_peer=bool(scenario.get("inject_credential_into_peer", False)),
            deny_origins=tuple(deny),
            clock=clock,
            **kwargs,
        )

    workflow = NotaryWorkflow(
        clock=clock,
        limits=limits,
        transport_factory=factory,
        caller=CallerConfig(
            router_url=router,
            model=scenario.get("model", "qwen3.8-flash"),
            credential=credential,
        ),
        responder=scripted_responder(scenario.get("consent", "approve")),
        fixtures_root=fixtures_root,
        links=scenario.get("links", {}),
        peer_policy=scenario.get("peer_policy"),
        seed=seed,
        kid=kid,
    )
    return workflow.run({"base": scenario["base"], "network": scenario["network"]})


def _compare(outcome: Outcome, expected: dict) -> tuple[bool, dict]:
    diff: dict[str, Any] = {}
    statuses = outcome.statuses()
    if expected.get("verdict") and expected["verdict"] != outcome.verdict:
        diff["verdict"] = {"expected": expected["verdict"], "actual": outcome.verdict}
    for probe_id, status in (expected.get("statuses") or {}).items():
        if statuses.get(probe_id) != status:
            diff.setdefault("statuses", {})[probe_id] = {"expected": status, "actual": statuses.get(probe_id)}
    return (not diff), diff


def replay_all(
    *,
    fixtures_root: str | Path = DEFAULT_FIXTURES,
    scenarios_path: str | Path = DEFAULT_SCENARIOS,
    seed: bytes = DEMO_SEED,
    kid: str = KID,
    issued_ms: int = ISSUED_MS,
    limits: Limits | None = None,
) -> dict:
    table = load_scenarios(scenarios_path)
    runs: list[ScenarioRun] = []
    for scenario in table["scenarios"]:
        outcome = run_scenario(
            scenario,
            fixtures_root=fixtures_root,
            seed=seed,
            kid=kid,
            issued_ms=issued_ms,
            limits=limits,
        )
        ok, diff = _compare(outcome, scenario.get("expect", {}))
        runs.append(ScenarioRun(scenario["id"], scenario.get("note", ""), outcome, scenario.get("expect", {}), ok, diff))

    keys = keys_document(seed, kid, issued_ms)
    totals = {
        "scenarios": len(runs),
        "ok": sum(1 for run in runs if run.ok),
        "failed": sum(1 for run in runs if not run.ok),
        "checks": sum(len(run.outcome.results) for run in runs),
        "pass": sum(sum(1 for result in run.outcome.results if result.status == "pass") for run in runs),
        "fail": sum(sum(1 for result in run.outcome.results if result.status == "fail") for run in runs),
        "skip": sum(sum(1 for result in run.outcome.results if result.status == "skip") for run in runs),
    }
    return {
        "issuer": ISSUER,
        "spec": SPEC,
        "generated_at": iso_from_ms(issued_ms),
        "kid": kid,
        "keys": keys,
        "totals": totals,
        "scenarios": [run.as_dict() for run in runs],
    }


def report_markdown(report: dict) -> str:
    lines = [
        "# Agent Notary - offline replay report",
        "",
        f"- Spec: `{report['spec']}`",
        f"- Issuer: `{report['issuer']}`",
        f"- Generated (fixed clock): {report['generated_at']}",
        f"- Signing key: `{report['kid']}` ({'public demo key' if report['kid'] == KID else 'deployment key generated with keygen; seed kept out of the repository'})",
        "",
        "| Scenario | Verdict | P1 | P2 | P3 | P4 | P5 | P6 | P7 | Match |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for scenario in report["scenarios"]:
        statuses = scenario["actual"]["statuses"]
        cells = " | ".join(statuses.get(probe, "-") for probe in ("P1", "P2", "P3", "P4", "P5", "P6", "P7"))
        lines.append(
            f"| {scenario['id']} | {scenario['actual']['verdict']} | {cells} | {'yes' if scenario['ok'] else 'NO'} |"
        )
    totals = report["totals"]
    lines += [
        "",
        f"Scenarios: {totals['scenarios']} ({totals['ok']} as expected, {totals['failed']} unexpected). "
        f"Probe results: {totals['pass']} pass, {totals['fail']} fail, {totals['skip']} skip across {totals['checks']} checks.",
        "",
        "A `skip` is never counted as a pass; the verdict `pass_with_skips` marks a run where every executed check passed.",
    ]
    return "\n".join(lines) + "\n"
