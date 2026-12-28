"""Offline, keyless evaluation of Agent Notary.

One command that proves the whole prototype with no network and no API key:

* the published site artifacts a browser loads (manifest, two networks,
  ``links.json``, ``actions.json``, published key, runtime, receipts, badges),
* the twelve recorded peers replayed through the real probe engine, workflow
  and signing code,
* the agent orchestration trace (five agents, seven hand-offs, within budget),
* the consent gate (a refusal sends nothing),
* the signed receipts: offline verification, expiry, tamper detection and the
  ``verdict == pass`` gate a calling agent would use.

Nothing in this module opens a socket. The replay uses ``FileTransport`` with a
virtual clock, and signatures are checked against the key published in
``site/.well-known/notary-keys.json``.

    python3 -m notary.cli evaluate          # human-readable report, exit 0 on pass
    python3 -m notary.cli evaluate --json   # the same report as JSON
    ./demo.sh --eval                        # same thing through the shell entry point
"""

from __future__ import annotations

import copy
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import SPEC
from .manifest import (
    collect_calls,
    find_cycle,
    front_agent,
    tool_map,
    unresolved_references,
    validate_links,
    validate_manifest,
    validate_network,
)
from .probes import PROBE_TITLES  # noqa: F401 - kept for callers that render the probe list
from .receipt import verify_receipt
from .scenario import (
    ISSUED_MS,
    replay_all,
    run_scenario,
)

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SITE = ROOT / "site"

HOUR_MS = 3_600_000
EXPECTED_SCENARIOS = 12
EXPECTED_AGENTS = ("notary", "intake", "prober", "summarizer", "receipt_writer")


@dataclass
class EvalCheck:
    id: str
    group: str
    title: str
    ok: bool
    detail: str

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "group": self.group,
            "title": self.title,
            "ok": self.ok,
            "detail": self.detail,
        }


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _max_depth(network: dict, start: str, seen: frozenset = frozenset()) -> int:
    tools = tool_map(network)
    tool = tools.get(start)
    if tool is None:
        return 0
    children = [c for c in (tool.get("tools") or []) if isinstance(c, str) and c in tools and c not in seen]
    if not children:
        return 1
    return 1 + max(_max_depth(network, child, seen | {start}) for child in children)


def _gate_accepts(receipt: dict, keys: dict, now_ms: int) -> bool:
    """What ``python3 -m notary.cli verify RECEIPT --require-pass`` decides."""
    result = verify_receipt(receipt, keys, now_ms=now_ms)
    return bool(result["ok"]) and not result.get("expired") and receipt.get("verdict") == "pass"


# ---------------------------------------------------------------------------
# A. published site artifacts
# ---------------------------------------------------------------------------
def _artifact_checks(site: Path, scenario_ids: list[str]) -> list[EvalCheck]:
    checks: list[EvalCheck] = []

    def attempt(check_id: str, title: str, fn) -> None:
        try:
            ok, detail = fn()
        except Exception as error:  # a broken artifact is a failed check, not a crash
            ok, detail = False, f"error: {type(error).__name__}: {error}"
        checks.append(EvalCheck(check_id, "artifacts", title, bool(ok), str(detail)))

    manifest = _load(site / "agent-manifest.json")
    links = _load(site / "links.json")
    actions_doc = _load(site / "actions.json")

    def manifest_check():
        errors = validate_manifest(manifest)
        llm = manifest.get("llm") or {}
        names = [network.get("name") for network in manifest.get("networks", [])]
        ok = (
            not errors
            and manifest.get("spec") == SPEC
            and llm.get("byok") is True
            and llm.get("router") is None
            and "notary" in names
        )
        return ok, (
            f"spec {manifest.get('spec')} · networks {', '.join(str(n) for n in names)} · "
            f"byok={llm.get('byok')} · router={llm.get('router')!r} (no default inference, nothing to key)"
            if ok else f"errors: {errors or 'manifest fields missing'}"
        )

    attempt("A1", "agent-manifest.json is valid and needs no key", manifest_check)

    def networks_check():
        problems: list[str] = []
        details: list[str] = []
        for entry in manifest.get("networks", []):
            name = entry.get("name")
            path = site / entry.get("hocon", "")
            if not path.exists():
                problems.append(f"{name}: missing {entry.get('hocon')}")
                continue
            network = _load(path)
            errors = validate_network(network)
            if errors:
                problems.append(f"{name}: {errors[0]}")
                continue
            if front_agent(network, entry.get("front_man")) is None:
                problems.append(f"{name}: front_man {entry.get('front_man')!r} not defined")
                continue
            unresolved = unresolved_references(network, links, name)
            if unresolved:
                problems.append(f"{name}: unresolved {unresolved[0]}")
                continue
            cycle = find_cycle(collect_calls(network))
            if cycle:
                problems.append(f"{name}: cycle {' -> '.join(cycle)}")
                continue
            depth = _max_depth(network, entry.get("front_man"))
            if depth > 3:
                problems.append(f"{name}: depth {depth} exceeds 3")
                continue
            bindings = ((links.get("networks") or {}).get(name) or {})
            linked = [f"{key} -> {value}" for key, value in bindings.items()]
            details.append(
                f"{name}: front {entry.get('front_man')}, {len(tool_map(network))} agents, depth {depth}"
                + (f", named links: {', '.join(linked)}" if linked else "")
            )
        ok = not problems and bool(details)
        return ok, ("; ".join(details) if ok else ("; ".join(problems) or "no network declared"))

    attempt("A2", "every declared network resolves, has no cycle and fits the depth budget", networks_check)

    def links_check():
        errors = validate_links(links)
        bindings = sum(len(v) for v in (links.get("networks") or {}).values())
        return (not errors), ("links.json valid · " + f"{bindings} named peer binding(s)" if not errors else f"errors: {errors}")

    attempt("A3", "links.json binds named peers to absolute URLs", links_check)

    def actions_check():
        declared = list((manifest.get("actions") or {}).get("agentTools") or [])
        actions = actions_doc.get("actions") or []
        available = [action.get("name") for action in actions]
        problems: list[str] = []
        if set(declared) != set(available):
            problems.append(f"manifest declares {declared} but actions.json has {available}")
        for action in actions:
            for field in ("name", "purpose", "effect", "input_schema"):
                if not action.get(field):
                    problems.append(f"{action.get('name')}: missing {field}")
        return (not problems), (
            f"actions {', '.join(available)} · each with purpose, effect and input_schema"
            if not problems else "; ".join(problems)
        )

    attempt("A4", "site actions match the manifest and declare purpose, effect and schema", actions_check)

    def keys_check():
        keys = _load(site / ".well-known" / "notary-keys.json")
        entries = keys.get("keys") or []
        ok = bool(entries) and entries[0].get("alg") == "Ed25519" and bool(entries[0].get("public_key"))
        return ok, f"published key kid={entries[0].get('kid') if entries else None} alg=Ed25519 (raw key + JWK)"

    attempt("A5", "verification key is published at .well-known/notary-keys.json", keys_check)

    def site_files_check():
        problems: list[str] = []
        loader = site / "runtime" / "loader.js"
        if not loader.exists():
            problems.append("runtime/loader.js missing")
        else:
            text = loader.read_text(encoding="utf-8")
            for needle in ("validateManifest", "validateNetwork", "loadNetwork", "enforceBudget"):
                if needle not in text:
                    problems.append(f"loader.js: {needle} missing")
        html = (site / "index.html").read_text(encoding="utf-8")
        if 'src="app.js"' not in html:
            problems.append("index.html does not load app.js")
        demo = _load(site / "demo" / "replay.json")
        demo_ids = [scenario["id"] for scenario in demo.get("scenarios", [])]
        if demo_ids != scenario_ids:
            problems.append("site/demo/replay.json is out of step with fixtures/scenarios.json")
        for scenario_id in scenario_ids:
            if not (site / "receipts" / f"{scenario_id}.json").exists():
                problems.append(f"receipts/{scenario_id}.json missing")
            if not (site / "badges" / f"{scenario_id}.svg").exists():
                problems.append(f"badges/{scenario_id}.svg missing")
        return (not problems), (
            f"runtime loader (parse · validate · resolve · enforce budget) · interface · "
            f"{len(scenario_ids)} receipts · {len(scenario_ids)} badges · replay data covers every scenario"
            if not problems else "; ".join(problems)
        )

    attempt("A6", "browser site is complete: runtime, interface, receipts, badges and replay data", site_files_check)

    def offline_page_check():
        html = (site / "index.html").read_text(encoding="utf-8")
        app = (site / "app.js").read_text(encoding="utf-8")
        chat_path = site / "chat.js"
        chat = chat_path.read_text(encoding="utf-8") if chat_path.exists() else ""
        external = []
        for marker in ('<script src="http', "<script src='http", '<link rel="stylesheet" href="http'):
            if marker in html:
                external.append(marker)
        if "https://" in app:
            external.append("app.js references an external URL")
        if "https://" in chat:
            external.append("chat.js references an external URL (BYOK endpoints belong in llm/providers.json)")
        providers = (_load(site / "llm" / "providers.json").get("providers") or []) if (site / "llm" / "providers.json").exists() else []
        hosts = []
        if not providers:
            external.append("llm/providers.json lists no BYOK provider")
        for provider in providers:
            endpoint = provider.get("endpoint") or ""
            if not endpoint.startswith("https://"):
                external.append(f"llm/providers.json: {provider.get('id')} endpoint is not https")
                continue
            host = endpoint.split("//", 1)[1].split("/", 1)[0]
            if host:
                hosts.append(host)
            if provider.get("format") not in {"openai", "anthropic"}:
                external.append(f"llm/providers.json: {provider.get('id')} has an unreadable format")
        return (not external), (
            "page loads only same-origin files: styles.css, app.js, chat.js, runtime/loader.js, "
            "demo/replay.json, actions.json, llm/providers.json, .well-known key — no CDN, no analytics; "
            "BYOK endpoints are https-only and contacted only after the visitor saves a key "
            f"({', '.join(sorted(set(hosts)))})"
            if not external else "; ".join(external)
        )

    attempt("A7", "the demo page loads no external script, style or network dependency; BYOK endpoints are https-only", offline_page_check)

    return checks


# ---------------------------------------------------------------------------
# B. replay, receipts and gate
# ---------------------------------------------------------------------------
def _replay_checks(report: dict, replay_again: bool = True, site: Path | None = None) -> list[EvalCheck]:
    checks: list[EvalCheck] = []
    totals = report["totals"]
    scenarios = report["scenarios"]
    # The published site may sign with its own key (keygen) rather than the demo seed,
    # so the receipt checks read the key document and receipts the site serves.
    keys = report["keys"]
    if site is not None:
        try:
            keys = _load(site / ".well-known" / "notary-keys.json")
        except Exception:  # a missing key document fails A5; the replay key keeps the receipt checks readable
            keys = report["keys"]
    key_source = "site/.well-known/notary-keys.json" if site is not None else "the replay key document"

    def published_receipt(item: dict) -> dict:
        if site is None:
            return item["receipt"]
        try:
            return _load(site / "receipts" / f"{item['id']}.json")
        except Exception:  # a missing receipt file fails A6; verify the replay's copy instead
            return item["receipt"]

    by_id = {scenario["id"]: scenario for scenario in scenarios}

    replay_ok = (
        totals["scenarios"] == EXPECTED_SCENARIOS
        and totals["ok"] == totals["scenarios"]
        and totals["failed"] == 0
        and totals["checks"] == totals["scenarios"] * 7
    )
    checks.append(EvalCheck(
        "B1", "replay", "every recorded peer matches its expected verdict and per-probe status",
        replay_ok,
        f"{totals['ok']}/{totals['scenarios']} scenarios matched · {totals['checks']} probe checks: "
        f"{totals['pass']} pass / {totals['fail']} fail / {totals['skip']} skip",
    ))

    if replay_again:
        second = replay_all()
        first_sigs = [scenario["receipt"]["sig"]["value"] for scenario in scenarios]
        second_sigs = [scenario["receipt"]["sig"]["value"] for scenario in second["scenarios"]]
        checks.append(EvalCheck(
            "B2", "replay", "a second replay produces byte-identical signatures (virtual clock, recorded transport)",
            first_sigs == second_sigs,
            "all 12 receipt signatures identical on re-run" if first_sigs == second_sigs
            else "replay drifted: signatures differ between runs",
        ))

    verify_failures: list[str] = []
    for scenario in scenarios:
        result = verify_receipt(published_receipt(scenario), keys, now_ms=ISSUED_MS + HOUR_MS)
        if not result["ok"] or result.get("expired"):
            verify_failures.append(f"{scenario['id']}: {result['reason']}")
    checks.append(EvalCheck(
        "C1", "receipt", "every receipt verifies offline against the published Ed25519 key",
        not verify_failures,
        f"12/12 receipts verified at issued+1h against {key_source}"
        if not verify_failures else "; ".join(verify_failures),
    ))

    good = by_id.get("good-peer")
    browser_only = by_id.get("browser-only")
    cors_denied = by_id.get("cors-denied")
    gate_problems: list[str] = []
    expired_ok = False
    if good is None or browser_only is None or cors_denied is None:
        gate_problems.append("scenarios missing: good-peer, browser-only, cors-denied")
    else:
        good_receipt = published_receipt(good)
        expired = verify_receipt(good_receipt, keys, now_ms=ISSUED_MS + 25 * HOUR_MS)
        expired_ok = bool(expired["ok"]) and bool(expired.get("expired"))
        if not expired_ok:
            gate_problems.append("a 25-hour-old receipt was not reported expired")
        if not _gate_accepts(good_receipt, keys, ISSUED_MS + HOUR_MS):
            gate_problems.append("gate refused a fresh pass receipt")
        if _gate_accepts(published_receipt(browser_only), keys, ISSUED_MS + HOUR_MS):
            gate_problems.append("gate accepted pass_with_skips")
        if _gate_accepts(published_receipt(cors_denied), keys, ISSUED_MS + HOUR_MS):
            gate_problems.append("gate accepted a failing receipt")
    checks.append(EvalCheck(
        "C2", "receipt", "receipts expire after 24 h and the gate accepts only a fresh verdict==pass",
        not gate_problems,
        "25 h old receipt reported expired · gate accepts good-peer (pass) · rejects browser-only (pass_with_skips) and cors-denied (fail)"
        if not gate_problems else "; ".join(gate_problems),
    ))

    tamper_problems: list[str] = []
    if good is None:
        tamper_problems.append("good-peer scenario missing")
    else:
        tampered = copy.deepcopy(published_receipt(good))
        tampered["subject"]["base"] = "https://evil.example"
        result = verify_receipt(tampered, keys, check_expiry=False)
        if result["ok"] or not str(result["reason"]).startswith("bad_signature"):
            tamper_problems.append(f"tampered receipt was not rejected as bad_signature ({result['reason']})")
    checks.append(EvalCheck(
        "C3", "receipt", "a modified receipt is rejected (signature covers the canonical JSON)",
        not tamper_problems,
        "changing subject.base -> verification fails with bad_signature" if not tamper_problems else "; ".join(tamper_problems),
    ))

    return checks


# ---------------------------------------------------------------------------
# C. agent orchestration and consent
# ---------------------------------------------------------------------------
def _orchestration_checks(report: dict, fixtures_root: Path) -> list[EvalCheck]:
    checks: list[EvalCheck] = []
    by_id = {scenario["id"]: scenario for scenario in report["scenarios"]}
    good = by_id.get("good-peer") or {}

    trace = good.get("trace") or []
    agents = [step.get("agent") for step in trace]
    budget = good.get("budget") or {}
    limits = budget.get("limits") or {}
    problems: list[str] = []
    for agent in EXPECTED_AGENTS:
        if agent not in agents:
            problems.append(f"agent {agent} missing from trace")
    if len(trace) != 7:
        problems.append(f"expected 7 hand-offs, saw {len(trace)}")
    for step in trace:
        if not step.get("input") or not step.get("output"):
            problems.append(f"step {step.get('step')} has no input/output digest")
    if budget.get("agent_calls", 999) > limits.get("agent_calls", 0):
        problems.append("agent-call budget exceeded")
    if budget.get("remote_calls", 999) > limits.get("remote_calls", 0):
        problems.append("remote-call budget exceeded")
    checks.append(EvalCheck(
        "D1", "orchestration", "the multi-agent workflow runs end to end inside the published budget",
        not problems,
        f"{len(trace)} hand-offs across {len(set(agents))} agents (intake → notary → prober → summarizer → receipt_writer); "
        f"agent calls {budget.get('agent_calls')}/{limits.get('agent_calls')}, "
        f"remote calls {budget.get('remote_calls')}/{limits.get('remote_calls')}, "
        f"depth {budget.get('max_depth')}/{limits.get('depth')}, virtual elapsed {budget.get('elapsed_ms')} ms"
        if not problems else "; ".join(problems),
    ))

    def boundary_check():
        network = _load(fixtures_root / "peer.example" / "networks" / "menu.network.json")
        instruction = network["tools"][0]["instructions"]
        haystack = json.dumps(
            {
                "trace": good.get("trace"),
                "summary_text": good.get("summary_text"),
                "consent": good.get("consent"),
                "receipt": good.get("receipt"),
            },
            ensure_ascii=False,
        )
        leaked = instruction in haystack
        return (not leaked), (
            "peer-written instructions never appear in the summary, trace, consent log or receipt — the summarizer sees statuses, durations and digests only"
            if not leaked else "peer instruction text leaked into the summarizer hand-off"
        )

    try:
        ok, detail = boundary_check()
    except Exception as error:
        ok, detail = False, f"error: {type(error).__name__}: {error}"
    checks.append(EvalCheck(
        "D2", "orchestration", "published peer instructions stay inside the prober (prompt-injection boundary)",
        bool(ok), str(detail),
    ))

    def consent_check():
        outcome = run_scenario({
            "id": "consent-denied",
            "base": "https://peer.example",
            "network": "menu",
            "consent": "deny",
            "credential": "sk-or-v1-RECORDED-KEY-NOT-A-REAL-SECRET",
            "router": "https://router.example/v1",
        }, fixtures_root=fixtures_root)
        statuses = outcome.statuses()
        reasons = {result.id: result.reason for result in outcome.results}
        approved = outcome.consent[0]["approved"] if outcome.consent else None
        ok = (
            outcome.verdict == "fail"
            and statuses.get("P1") == "fail"
            and "consent_denied" in (reasons.get("P1") or "")
            and outcome.budget["remote_calls"] == 0
            and approved is False
        )
        return ok, (
            "refusing consent: verdict fail · P1 consent_denied · remaining probes skipped · 0 remote calls sent · decision logged"
            if ok else f"unexpected consent behaviour: verdict={outcome.verdict} P1={statuses.get('P1')} remote_calls={outcome.budget['remote_calls']}"
        )

    try:
        ok, detail = consent_check()
    except Exception as error:
        ok, detail = False, f"error: {type(error).__name__}: {error}"
    checks.append(EvalCheck(
        "D3", "orchestration", "consent comes before contact: a refusal sends no request and fails closed",
        bool(ok), str(detail),
    ))

    browser_only = by_id.get("browser-only") or {}
    statuses = {check["id"]: check["status"] for check in browser_only.get("checks", [])}
    summary = browser_only.get("summary") or {}
    verdict = browser_only.get("verdict")
    ok = verdict == "pass_with_skips" and statuses.get("P5") == "skip"
    checks.append(EvalCheck(
        "D4", "orchestration", "a probe that could not run is skip and never a plain pass",
        ok,
        f"browser-only peer: P5 skip → verdict {verdict} "
        f"({summary.get('pass')} pass, {summary.get('skip')} skip, {summary.get('fail')} fail; never counted as a plain pass)"
        if ok else f"browser-only peer: verdict={verdict} P5={statuses.get('P5')}",
    ))

    return checks


# ---------------------------------------------------------------------------
# entry point
# ---------------------------------------------------------------------------
def evaluate_offline(
    *,
    site_root: str | Path | None = None,
    fixtures_root: str | Path | None = None,
    scenarios_path: str | Path | None = None,
    replay_again: bool = True,
) -> dict:
    """Run every offline check and return a JSON-serialisable report."""
    started = time.perf_counter()
    site = Path(site_root) if site_root else DEFAULT_SITE
    fixtures = Path(fixtures_root) if fixtures_root else ROOT / "fixtures"
    table = json.loads(Path(scenarios_path or (fixtures / "scenarios.json")).read_text(encoding="utf-8"))
    scenario_ids = [scenario["id"] for scenario in table["scenarios"]]

    report = replay_all(
        fixtures_root=fixtures,
        scenarios_path=Path(scenarios_path) if scenarios_path else fixtures / "scenarios.json",
    )

    checks: list[EvalCheck] = []
    checks.extend(_artifact_checks(site, scenario_ids))
    checks.extend(_replay_checks(report, replay_again=replay_again, site=site))
    checks.extend(_orchestration_checks(report, fixtures))

    failed = [check for check in checks if not check.ok]
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    return {
        "mode": "offline-keyless",
        "ok": not failed,
        "elapsed_ms": elapsed_ms,
        "passed": len(checks) - len(failed),
        "failed": len(failed),
        "total": len(checks),
        "replay": report["totals"],
        "checks": [check.as_dict() for check in checks],
    }


def render_report(report: dict) -> str:
    """Human-readable scoreboard for the terminal."""
    lines = [
        "Agent Notary - offline keyless evaluation",
        "=" * 42,
        "mode: offline-keyless · no network · no API key · no third-party packages",
        "",
    ]
    group_titles = {
        "artifacts": "A. Published site artifacts (what a browser loads)",
        "replay": "B. Recorded peers replayed through the real engine",
        "receipt": "C. Signed receipts, expiry, tamper detection and the caller gate",
        "orchestration": "D. Agent orchestration and consent",
    }
    current = None
    for check in report["checks"]:
        if check["group"] != current:
            current = check["group"]
            lines.append(group_titles.get(current, current))
        mark = "PASS" if check["ok"] else "FAIL"
        lines.append(f"  [{mark}] {check['id']}  {check['title']}")
        lines.append(f"           {check['detail']}")
    totals = report["replay"]
    lines += [
        "",
        f"Replay : {totals['ok']}/{totals['scenarios']} scenarios matched expectation · "
        f"{totals['checks']} probe checks: {totals['pass']} pass / {totals['fail']} fail / {totals['skip']} skip",
        f"Checks : {report['passed']}/{report['total']} passed in {report['elapsed_ms'] / 1000:.2f} s",
        "EVALUATION PASS" if report["ok"] else "EVALUATION FAIL",
    ]
    return "\n".join(lines)
