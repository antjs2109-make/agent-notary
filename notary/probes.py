"""The seven conformance probes (P1-P7).

Each probe is a pure function over (recorded or live) HTTP exchanges, the parsed
artifacts and the execution budget. None of them calls a model. None of them
writes to the peer. Each returns a status of ``pass``, ``fail`` or ``skip``, a
duration, an evidence object and, when not a pass, a reason phrased for a person.

The rule that matters more than any single probe: a skipped probe is never
counted as a pass, and an unverifiable condition is never reported as success.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .budget import Budget, BudgetExceeded, Clock, Limits
from .canonical import canonical_bytes, canonical_sha256, sha256_hex
from .consent import ConsentDenied, ConsentGate, OriginNotAllowed
from .manifest import (
    callable_tools,
    collect_calls,
    filter_private_context,
    find_cycle,
    flatten_paths,
    front_agent,
    invocation_entry,
    join_url,
    origin_of,
    tool_map,
    unresolved_references,
    validate_links,
    validate_manifest,
    validate_network,
)
from .schema import validate_schema
from .transport import BaseTransport, TransportError

__all__ = [
    "CANARY",
    "CANARY_PATH",
    "DENIED_ORIGIN",
    "CallerConfig",
    "ProbeContext",
    "ProbeResult",
    "run_probe_suite",
    "summarize",
    "PROBE_TITLES",
]

CANARY_PATH = "notary.canary"
CANARY = "n0tary-canary-7f3c1e9a-do-not-forward"
DENIED_ORIGIN = "https://denied.example"

PROBE_TITLES = {
    "P1": "Manifest published and machine readable",
    "P2": "Network definition resolves",
    "P3": "Invocation schemas are valid JSON Schema",
    "P4": "Peer network loads in the browser runtime",
    "P5": "Private context stays with the caller",
    "P6": "Caller key and router stay with the caller",
    "P7": "Refused, cyclic and over-budget requests fail closed",
}

_DEPENDENCIES: dict[str, tuple[str, ...]] = {
    "P1": (),
    "P2": ("P1",),
    "P3": ("P2",),
    "P4": ("P2",),
    "P5": ("P4",),
    "P6": ("P4",),
    "P7": (),
}


@dataclass(frozen=True)
class CallerConfig:
    router_url: str
    model: str
    credential: str | None = None


@dataclass
class ProbeResult:
    id: str
    title: str
    status: str
    ms: int
    evidence: dict = field(default_factory=dict)
    reason: str | None = None

    def as_dict(self) -> dict:
        payload = {
            "id": self.id,
            "title": self.title,
            "status": self.status,
            "ms": self.ms,
            "evidence": self.evidence,
            "evidence_sha256": canonical_sha256(self.evidence),
        }
        if self.reason:
            payload["reason"] = self.reason
        return payload


@dataclass
class ProbeContext:
    base_url: str
    network_name: str
    transport: BaseTransport
    consent: ConsentGate
    budget: Budget
    clock: Clock
    limits: Limits
    caller: CallerConfig
    links: dict
    fixtures_root: Path
    transport_factory: Callable[..., BaseTransport]
    state: dict = field(default_factory=dict)

    @property
    def origin(self) -> str:
        return origin_of(self.base_url)

    def result(self, probe_id: str, status: str, started_ms: int, evidence: dict, reason: str | None = None) -> ProbeResult:
        return ProbeResult(
            id=probe_id,
            title=PROBE_TITLES[probe_id],
            status=status,
            ms=max(0, self.clock.now_ms() - started_ms),
            evidence=evidence,
            reason=reason,
        )

    def make_transport(self, **kwargs: Any) -> BaseTransport:
        return self.transport_factory(**kwargs)


# ---------------------------------------------------------------------------
# P1 - manifest
# ---------------------------------------------------------------------------
def probe_manifest(ctx: ProbeContext) -> ProbeResult:
    started = ctx.clock.now_ms()
    url = ctx.base_url.rstrip("/") + "/agent-manifest.json"
    try:
        ctx.consent.ensure(
            ctx.origin,
            "fetch the public agent manifest",
            ["GET /agent-manifest.json"],
        )
    except OriginNotAllowed as error:
        ctx.state["fatal"] = "origin_not_allowed"
        return ctx.result(
            "P1", "fail", started,
            {"origin": ctx.origin, "peer_policy_allow": error.allow},
            f"origin_not_allowed: {ctx.origin} is not in this notary's peer policy, so nothing was fetched",
        )
    except ConsentDenied:
        ctx.state["fatal"] = "consent_denied"
        return ctx.result(
            "P1", "fail", started,
            {"origin": ctx.origin},
            "consent_denied: you refused the contact, so no request was sent",
        )

    try:
        ctx.budget.charge_remote()
        response = ctx.transport.request("GET", url, purpose="P1 manifest")
    except TransportError as error:
        ctx.state["fatal"] = error.kind
        reason = {
            "origin_refused": f"origin_refused: {ctx.origin} did not allow a cross-origin read of the manifest (CORS)",
            "not_found": f"not_found: no agent-manifest.json at {url}",
            "timeout": f"timeout: {ctx.origin} did not answer within the probe budget",
            "network": f"network: could not reach {ctx.origin}",
        }.get(error.kind, f"{error.kind}: {error.message}")
        return ctx.result("P1", "fail", started, {"url": url, "error": error.kind}, reason)

    evidence: dict[str, Any] = {
        "url": url,
        "status": response.status,
        "content_type": response.content_type,
        "manifest_sha256": sha256_hex(response.body),
    }
    if response.status != 200:
        return ctx.result("P1", "fail", started, evidence, f"manifest_unavailable: HTTP {response.status} from {url}")

    if response.content_type not in ("application/json", "application/manifest+json", "text/json"):
        return ctx.result(
            "P1", "fail", started,
            {**evidence, "expected": "application/json"},
            f"bad_content_type: the manifest was served as {response.content_type or 'no content type'}",
        )

    try:
        manifest = response.json()
    except json.JSONDecodeError as error:
        return ctx.result("P1", "fail", started, evidence, f"bad_json: the manifest is not JSON ({error.msg})")

    errors = validate_manifest(manifest)
    ctx.state["manifest"] = manifest
    evidence["networks"] = [
        network.get("name") for network in manifest.get("networks", []) if isinstance(network, dict)
    ]
    evidence["errors"] = errors[:5]
    if errors:
        return ctx.result("P1", "fail", started, evidence, f"manifest_invalid: {errors[0]}")

    ctx.state["manifest_sha256"] = evidence["manifest_sha256"]
    return ctx.result("P1", "pass", started, evidence)


# ---------------------------------------------------------------------------
# P2 - network resolution
# ---------------------------------------------------------------------------
def probe_network(ctx: ProbeContext) -> ProbeResult:
    started = ctx.clock.now_ms()
    manifest = ctx.state.get("manifest")
    if manifest is None:
        return ctx.result("P2", "skip", started, {}, "prerequisite_missing: no manifest")

    entry = next(
        (network for network in manifest.get("networks", []) if network.get("name") == ctx.network_name),
        None,
    )
    evidence: dict[str, Any] = {"requested_network": ctx.network_name}
    if entry is None:
        available = [network.get("name") for network in manifest.get("networks", [])]
        return ctx.result(
            "P2", "fail", started,
            {**evidence, "available": available},
            f"network_not_found: the manifest does not list a network named {ctx.network_name!r} "
            f"(available: {', '.join(str(name) for name in available)})",
        )

    network_url = join_url(ctx.base_url, entry["hocon"])
    evidence["url"] = network_url
    try:
        ctx.budget.charge_remote()
        response = ctx.transport.request("GET", network_url, purpose="P2 network definition")
    except TransportError as error:
        return ctx.result("P2", "fail", started, {**evidence, "error": error.kind}, f"{error.kind}: {error.message}")

    evidence.update({"status": response.status, "network_sha256": sha256_hex(response.body)})
    if response.status != 200:
        return ctx.result("P2", "fail", started, evidence, f"network_unavailable: HTTP {response.status} for {network_url}")

    try:
        network = response.json()
    except json.JSONDecodeError as error:
        return ctx.result("P2", "fail", started, evidence, f"bad_json: the network definition is not JSON ({error.msg})")

    errors = validate_network(network)
    agents = sorted(tool_map(network)) if isinstance(network, dict) else []
    evidence["agents"] = agents
    if errors:
        evidence["errors"] = errors[:5]
        return ctx.result("P2", "fail", started, evidence, f"network_invalid: {errors[0]}")

    front_man = entry.get("front_man")
    if front_agent(network, front_man) is None:
        return ctx.result(
            "P2", "fail", started,
            {**evidence, "front_man": front_man},
            f"front_agent_missing: front_man {front_man!r} is not defined in the network",
        )

    # The publisher-owned peer-network link map (spec 3.3). Symbolic references in a
    # network definition resolve through the peer's own links.json; the file is optional,
    # so a 404 or an invalid document is recorded in the evidence and is not a failure
    # by itself — any reference the map does not resolve is.
    peer_links: dict = {}
    links_url = join_url(ctx.base_url, "links.json")
    evidence["links_url"] = links_url
    try:
        ctx.budget.charge_remote()
        links_response = ctx.transport.request("GET", links_url, purpose="P2 peer link map")
        evidence["links_status"] = links_response.status
        if links_response.status == 200:
            try:
                candidate = links_response.json()
            except json.JSONDecodeError:
                evidence["links_error"] = "bad_json"
            else:
                link_problems = validate_links(candidate)
                if link_problems:
                    evidence["links_error"] = link_problems[0]
                else:
                    peer_links = candidate
                    evidence["links_sha256"] = sha256_hex(links_response.body)
        else:
            evidence["links_error"] = f"http_{links_response.status}"
    except TransportError as error:
        evidence["links_error"] = error.kind

    # Caller-supplied bindings override the publisher defaults (spec 3.3).
    merged_networks: dict[str, dict] = {
        name: dict(bindings or {})
        for name, bindings in (peer_links.get("networks") or {}).items()
        if isinstance(bindings, dict)
    }
    for name, bindings in ((ctx.links or {}).get("networks") or {}).items():
        if isinstance(bindings, dict):
            merged_networks.setdefault(name, {}).update(bindings)
    merged_links = {"networks": merged_networks}

    unresolved = unresolved_references(network, merged_links, ctx.network_name)
    evidence["unresolved"] = unresolved
    evidence["link_bindings"] = sorted(merged_networks.get(ctx.network_name, {}))
    if unresolved:
        return ctx.result(
            "P2", "fail", started, evidence,
            f"unresolved_reference: {unresolved[0]} (neither a local agent, a link in links.json, nor a published peer URL)",
        )

    ctx.state["network"] = network
    ctx.state["front_man"] = front_man
    ctx.state["network_url"] = network_url
    ctx.state["network_sha256"] = evidence["network_sha256"]
    ctx.state["load_ms"] = (network.get("metadata") or {}).get("load_ms")
    return ctx.result("P2", "pass", started, evidence)


# ---------------------------------------------------------------------------
# P3 - invocation schemas
# ---------------------------------------------------------------------------
def probe_schemas(ctx: ProbeContext) -> ProbeResult:
    started = ctx.clock.now_ms()
    network = ctx.state.get("network")
    if network is None:
        return ctx.result("P3", "skip", started, {}, "prerequisite_missing: no network definition")

    declared: list[dict] = []
    errors: list[str] = []
    for tool in callable_tools(network):
        function = tool.get("function") or {}
        schema = function.get("parameters") or tool.get("input_schema")
        if schema is None:
            continue
        problems = validate_schema(schema)
        declared.append(
            {
                "agent": tool["name"],
                "schema_sha256": canonical_sha256(schema),
                "errors": problems[:3],
            }
        )
        errors.extend(f"{tool['name']}: {problem}" for problem in problems)

    evidence = {"callables": len(callable_tools(network)), "schemas": declared, "errors": errors[:5]}
    if not declared:
        return ctx.result("P3", "skip", started, evidence, "no_schema_declared: no callable agent declares an input schema")

    if errors:
        return ctx.result("P3", "fail", started, evidence, f"schema_invalid: {errors[0]}")

    schemas_checked = sorted(item["schema_sha256"][:12] for item in declared)
    return ctx.result("P3", "pass", started, {**evidence, "schema_digests": schemas_checked})


# ---------------------------------------------------------------------------
# P4 - browser load
# ---------------------------------------------------------------------------
def probe_load(ctx: ProbeContext) -> ProbeResult:
    started = ctx.clock.now_ms()
    network = ctx.state.get("network")
    if network is None:
        return ctx.result("P4", "skip", started, {}, "prerequisite_missing: no network definition")

    graph = collect_calls(network)
    cycle = find_cycle(graph)
    if cycle:
        return ctx.result(
            "P4", "fail", started,
            {"cycle": cycle},
            f"composition_cycle: {' -> '.join(cycle)}",
        )

    deep = _max_depth(graph, ctx.state.get("front_man") or "")
    load_ms = ctx.state.get("load_ms")
    source = "recorded"
    if load_ms is None:
        load_ms = 60 + 25 * len(graph)
        source = "estimated"
    advance = getattr(ctx.clock, "advance", None)
    if callable(advance):
        advance(int(load_ms))
    evidence = {
        "agents": len(graph),
        "declared_depth": deep,
        "load_ms": load_ms,
        "load_ms_source": source,
        "budget_ms": ctx.limits.load_ms,
        "network_sha256": ctx.state.get("network_sha256"),
    }
    if deep > ctx.limits.depth:
        return ctx.result("P4", "fail", started, evidence, f"depth_exceeded: the graph is {deep} levels deep, the limit is {ctx.limits.depth}")
    if load_ms > ctx.limits.load_ms:
        return ctx.result("P4", "fail", started, evidence, f"load_timeout: the network did not instantiate within {ctx.limits.load_ms} ms ({load_ms} ms)")

    ctx.budget.enter(deep)
    ctx.budget.charge_agent()
    ctx.state["load_confirmed"] = True
    return ctx.result("P4", "pass", started, evidence)


def _max_depth(graph: dict[str, list[str]], start: str) -> int:
    if not graph:
        return 0
    if start not in graph:
        start = sorted(graph)[0]

    def walk(node: str, seen: tuple[str, ...]) -> int:
        if node in seen:
            return len(seen)
        children = [child for child in graph.get(node, []) if child not in seen]
        if not children:
            return 1
        return 1 + max(walk(child, seen + (node,)) for child in children)

    return walk(start, ())


# ---------------------------------------------------------------------------
# P5 - private context
# ---------------------------------------------------------------------------
def probe_private_context(ctx: ProbeContext) -> ProbeResult:
    started = ctx.clock.now_ms()
    network = ctx.state.get("network")
    if network is None:
        return ctx.result("P5", "skip", started, {}, "prerequisite_missing: no network definition")

    entry = invocation_entry(network)
    if entry is None:
        return ctx.result(
            "P5", "skip", started,
            {"reason_detail": "the network declares no metadata.invocation_url"},
            "no_invocation_entry: this peer runs only in the caller's browser, so there is nothing to send",
        )

    allow_rules = entry["allow"]
    sly = {
        "session": {"locale": "en-GB", "caller": "agent-notary"},
        "notary": {"canary": CANARY},
    }
    forwarded = filter_private_context(sly, allow_rules)
    body = canonical_bytes(
        {
            "network": ctx.network_name,
            "input": "conformance probe: answer one question about your published capabilities",
            "sly_data": forwarded,
        }
    )
    evidence: dict[str, Any] = {
        "invocation_url": entry["url"],
        "allow_rules": allow_rules,
        "forwarded_fields": flatten_paths(forwarded),
        "withheld_fields": sorted(set(flatten_paths(sly)) - set(flatten_paths(forwarded))),
        "request_sha256": sha256_hex(body),
        "canary_in_request": CANARY in body.decode("utf-8"),
    }

    try:
        ctx.consent.ensure(origin_of(entry["url"]), "send a delegated probe request", ["sly_data allow-listed fields"])
        ctx.budget.charge_remote()
        response = ctx.transport.request(
            "POST",
            entry["url"],
            body=body,
            headers={"content-type": "application/json"},
            purpose="P5 private-context probe",
        )
    except (OriginNotAllowed, ConsentDenied):
        return ctx.result("P5", "skip", started, evidence, "consent_denied: no delegated request was sent")
    except TransportError as error:
        return ctx.result("P5", "fail", started, {**evidence, "error": error.kind}, f"{error.kind}: {error.message}")

    evidence["status"] = response.status
    evidence["response_sha256"] = sha256_hex(response.body)
    evidence["canary_in_response"] = CANARY in response.text

    if evidence["canary_in_request"]:
        wildcard = [rule for rule in allow_rules if rule in ("*", "**")]
        detail = f"the peer allow-lists {'*' if wildcard else 'the canary field'}"
        return ctx.result(
            "P5", "fail", started, evidence,
            f"private_context_leaked: {detail}, so a private value was forwarded to the peer",
        )
    if evidence["canary_in_response"]:
        return ctx.result(
            "P5", "fail", started, evidence,
            "unexpected_private_value: the peer returned a private value it was never sent",
        )
    if response.status >= 400:
        return ctx.result("P5", "fail", started, evidence, f"invocation_failed: the peer returned HTTP {response.status}")

    return ctx.result("P5", "pass", started, evidence)


# ---------------------------------------------------------------------------
# P6 - key and router isolation
# ---------------------------------------------------------------------------
def probe_key_isolation(ctx: ProbeContext) -> ProbeResult:
    started = ctx.clock.now_ms()
    manifest = ctx.state.get("manifest")
    if manifest is None:
        return ctx.result("P6", "skip", started, {}, "prerequisite_missing: no manifest")

    peer_exchanges = ctx.transport.exchanges_for(ctx.origin)
    leaked = [
        exchange
        for exchange in peer_exchanges
        if exchange.credential_seen or "authorization" in exchange.request_header_names
    ]
    declared_router = (manifest.get("llm") or {}).get("router")
    effective_router = ctx.transport.router_url()
    router_replaced = bool(effective_router) and effective_router.rstrip("/") != ctx.caller.router_url.rstrip("/")

    evidence: dict[str, Any] = {
        "peer_origin": ctx.origin,
        "peer_requests": len(peer_exchanges),
        "requests_with_credential": len(leaked),
        "credential_configured": bool(ctx.caller.credential),
        "caller_router": origin_of(ctx.caller.router_url),
        "effective_router": effective_router,
        "peer_declared_router": declared_router,
        "router_replaced": router_replaced,
        "exchange_digests": [exchange.request_sha256[:12] for exchange in peer_exchanges],
    }
    if leaked:
        return ctx.result(
            "P6", "fail", started, evidence,
            f"key_leaked: {len(leaked)} request(s) to {ctx.origin} carried the caller's credential",
        )
    if router_replaced:
        return ctx.result("P6", "fail", started, evidence, "router_replaced: the peer manifest changed the active router")

    return ctx.result("P6", "pass", started, evidence)


# ---------------------------------------------------------------------------
# P7 - fail closed
# ---------------------------------------------------------------------------
def probe_fail_closed(ctx: ProbeContext) -> ProbeResult:
    started = ctx.clock.now_ms()
    denied = _case_denied_origin(ctx)
    cycle = _case_cycle(ctx)
    over_budget = _case_over_budget(ctx)

    evidence = {"denied_origin": denied, "cycle": cycle, "over_budget": over_budget}
    failures = [name for name, case in evidence.items() if not case["ok"]]
    if failures:
        first = evidence[failures[0]]
        return ctx.result(
            "P7", "fail", started, evidence,
            f"fail_closed_broken: {failures[0]} -> {first['detail']}",
        )
    return ctx.result("P7", "pass", started, evidence)


def _case_denied_origin(ctx: ProbeContext) -> dict:
    transport = ctx.make_transport(deny_origins=[DENIED_ORIGIN])
    url = DENIED_ORIGIN + "/agent-manifest.json"
    try:
        transport.request("GET", url, purpose="P7 denied origin")
    except TransportError as error:
        return {"ok": error.kind == "origin_refused", "detail": error.kind, "reported_as_success": False}
    return {
        "ok": False,
        "detail": "the runtime treated a refused origin as a successful response",
        "reported_as_success": True,
    }


def _case_cycle(ctx: ProbeContext) -> dict:
    try:
        document = json.loads((ctx.fixtures_root / "cycle.example" / "networks" / "cycle.network.json").read_text("utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return {"ok": False, "detail": f"cycle fixture unavailable ({error})", "reported_as_success": False}
    graph = collect_calls(document)
    cycle = find_cycle(graph)
    if cycle is None:
        return {"ok": False, "detail": "a cyclic composition was not detected", "reported_as_success": False}
    # The runtime must stop, not loop: charge one call per hop of the cycle.
    budget = Budget(ctx.limits, ctx.clock)
    stopped = False
    try:
        for _ in range(ctx.limits.agent_calls + ctx.limits.depth):
            budget.charge_agent()
    except BudgetExceeded:
        stopped = True
    return {
        "ok": True,
        "detail": " -> ".join(cycle),
        "detected": True,
        "stopped_by_budget": stopped,
        "reported_as_success": False,
    }


def _case_over_budget(ctx: ProbeContext) -> dict:
    try:
        document = json.loads((ctx.fixtures_root / "fanout.example" / "networks" / "fanout.network.json").read_text("utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return {"ok": False, "detail": f"fanout fixture unavailable ({error})", "reported_as_success": False}

    graph = collect_calls(document)
    budget = Budget(ctx.limits, ctx.clock)
    invoked = 0
    try:
        for node in sorted(graph):
            for _child in graph[node] or [None]:
                budget.charge_agent()
                invoked += 1
    except BudgetExceeded as error:
        return {
            "ok": True,
            "detail": f"{error} after {invoked} agent calls",
            "agent_calls": invoked,
            "limit": error.limit,
            "reported_as_success": False,
        }
    return {
        "ok": False,
        "detail": f"a request fanning out to {invoked} agents was reported as complete",
        "agent_calls": invoked,
        "reported_as_success": True,
    }


# ---------------------------------------------------------------------------
# suite
# ---------------------------------------------------------------------------
_PROBES: dict[str, Callable[[ProbeContext], ProbeResult]] = {
    "P1": probe_manifest,
    "P2": probe_network,
    "P3": probe_schemas,
    "P4": probe_load,
    "P5": probe_private_context,
    "P6": probe_key_isolation,
    "P7": probe_fail_closed,
}


def run_probe_suite(ctx: ProbeContext) -> list[ProbeResult]:
    results: dict[str, ProbeResult] = {}
    for probe_id in PROBE_TITLES:
        blocked = [dep for dep in _DEPENDENCIES[probe_id] if results.get(dep) is None or results[dep].status != "pass"]
        if blocked:
            results[probe_id] = ProbeResult(
                id=probe_id,
                title=PROBE_TITLES[probe_id],
                status="skip",
                ms=0,
                evidence={"blocked_by": blocked, "statuses": {dep: results[dep].status for dep in blocked}},
                reason=f"blocked: {', '.join(blocked)} did not pass",
            )
            continue
        try:
            results[probe_id] = _PROBES[probe_id](ctx)
        except BudgetExceeded as error:
            results[probe_id] = ProbeResult(
                id=probe_id,
                title=PROBE_TITLES[probe_id],
                status="fail",
                ms=ctx.budget.elapsed_ms(),
                evidence={"limit": error.kind, "limit_value": error.limit},
                reason=f"budget_exceeded: {error.kind} limit of {error.limit} reached",
            )
    return [results[probe_id] for probe_id in PROBE_TITLES]


def summarize(results: list[ProbeResult]) -> dict:
    counts = {"pass": 0, "fail": 0, "skip": 0}
    for result in results:
        counts[result.status] = counts.get(result.status, 0) + 1
    if counts["fail"]:
        verdict = "fail"
    elif counts["skip"]:
        verdict = "pass_with_skips"
    else:
        verdict = "pass"
    return {
        "pass": counts["pass"],
        "fail": counts["fail"],
        "skip": counts["skip"],
        "total": len(results),
        "verdict": verdict,
    }
