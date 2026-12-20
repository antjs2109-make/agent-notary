"""The multi-agent workflow.

The notary site publishes two networks: ``notary`` (the front agent a person or
another agent talks to) and ``probe-runner`` (the internal network that executes
the probes). This module is the deterministic equivalent of running that graph:
each step is an agent, every hand-off records an input and output digest, and the
execution budget is charged per step. Swapping this for a model-driven runtime
does not change the receipt, because the receipt only describes what the prober
observed.

The one rule the workflow exists to protect is the prompt-injection boundary:
published peer instructions are untrusted input (spec section 5), so they are
never handed to the summarizer. The summarizer sees statuses, durations, digests
and the notary's own reason strings - nothing the peer wrote.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from .badge import badge_svg
from .budget import Budget, BudgetExceeded, Clock, Limits
from .canonical import canonical_sha256
from .consent import ConsentGate
from .manifest import normalize_base
from .probes import CallerConfig, ProbeContext, ProbeResult, run_probe_suite, summarize
from .receipt import build_receipt, sign_receipt
from .transport import BaseTransport

__all__ = ["RequestRejected", "Outcome", "NotaryWorkflow", "AGENTS"]


class RequestRejected(Exception):
    """The request never became a probe run, so no receipt was issued."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


AGENTS = ("notary", "intake", "prober", "summarizer", "receipt_writer")

_LOOPBACK = {"127.0.0.1", "localhost", "::1", "[::1]"}
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass
class Outcome:
    request: dict
    subject: dict
    results: list[ProbeResult]
    summary: dict
    receipt: dict
    trace: list[dict]
    summary_text: str
    budget: dict
    consent: list[dict]
    badge: str

    @property
    def verdict(self) -> str:
        return self.summary["verdict"]

    def statuses(self) -> dict[str, str]:
        return {result.id: result.status for result in self.results}

    def as_dict(self) -> dict:
        return {
            "request": self.request,
            "subject": self.subject,
            "verdict": self.verdict,
            "summary": self.summary,
            "checks": [result.as_dict() for result in self.results],
            "receipt": self.receipt,
            "trace": self.trace,
            "summary_text": self.summary_text,
            "budget": self.budget,
            "consent": self.consent,
            "badge_svg": self.badge,
        }


@dataclass
class NotaryWorkflow:
    clock: Clock
    limits: Limits
    transport_factory: Callable[..., BaseTransport]
    caller: CallerConfig
    responder: Callable
    fixtures_root: Path
    links: dict = field(default_factory=dict)
    peer_policy: list[str] | None = None
    seed: bytes | None = None
    kid: str = "notary-2027-01"
    ttl_seconds: int = 86_400
    require_consent: bool = True

    # -- public -----------------------------------------------------------
    def run(self, request: dict) -> Outcome:
        self.budget = Budget(self.limits, self.clock)
        self.trace: list[dict] = []
        issued_ms = self.clock.now_ms()

        intake = self._step("intake", "normalise_request", request, self._intake)
        self.budget.charge_agent()

        ctx = self._context(intake)
        self._trace("notary", "delegate", "prober", {"network": intake["network"]}, {"contract": "P1-P7"})
        self.budget.charge_agent()

        results = run_probe_suite(ctx)
        self._trace(
            "prober", "run_suite", "probe_suite",
            {"subject": ctx.base_url},
            {"statuses": {result.id: result.status for result in results}},
        )
        self.budget.charge_agent()

        safe = self._redact(results)
        self._trace(
            "prober", "delegate", "summarizer",
            {"checks": len(results)},
            {"contract": "statuses, durations and digests only; no peer-written text"},
        )
        summary_text = self._step("summarizer", "summarise", safe, self._summarize)
        self.budget.charge_agent()

        summary = summarize(results)
        subject = {
            "base": ctx.base_url,
            "network": ctx.network_name,
            "manifest_sha256": ctx.state.get("manifest_sha256"),
            "network_sha256": ctx.state.get("network_sha256"),
        }
        receipt = build_receipt(
            subject=subject,
            results=results,
            summary=summary,
            limits=self.limits,
            issued_ms=issued_ms,
            ttl_seconds=self.ttl_seconds,
        )
        unsigned_digest = canonical_sha256(receipt)

        self._trace(
            "notary", "delegate", "receipt_writer",
            {"verdict": summary["verdict"]},
            {"contract": "sign the canonical receipt and return its digest"},
        )

        if self.seed is None:
            raise RuntimeError("the workflow needs a signing seed to issue a receipt")
        receipt = sign_receipt(receipt, self.seed, self.kid)
        self._trace(
            "receipt_writer", "sign", "ed25519",
            {"receipt_sha256": unsigned_digest},
            {"receipt_sha256": canonical_sha256(receipt), "kid": self.kid},
        )
        self.budget.charge_agent()

        host = urlparse(ctx.base_url).netloc
        badge = badge_svg(
            verdict=summary["verdict"],
            passed=summary["pass"],
            total=summary["total"],
            skipped=summary["skip"],
            expires=receipt["expires_at"][:10],
            subject_host=host,
        )

        return Outcome(
            request={"base": ctx.base_url, "network": ctx.network_name},
            subject=subject,
            results=results,
            summary=summary,
            receipt=receipt,
            trace=self.trace,
            summary_text=summary_text,
            budget=self.budget.snapshot(),
            consent=ctx.consent.as_list(),
            badge=badge,
        )

    # -- steps ------------------------------------------------------------
    def _intake(self, request: dict) -> dict:
        if not isinstance(request, dict):
            raise RequestRejected("bad_request: expected an object")
        base = request.get("base")
        network = request.get("network")
        if not isinstance(base, str) or not base.strip():
            raise RequestRejected("bad_request: a peer site base URL is required")
        try:
            base = normalize_base(base)
        except ValueError as error:
            raise RequestRejected(f"bad_url: {error}") from error

        parsed = urlparse(base)
        if parsed.scheme == "http" and parsed.hostname not in _LOOPBACK:
            raise RequestRejected("https_required: a public peer must be served over HTTPS")

        if not isinstance(network, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", network):
            raise RequestRejected("bad_request: a network name is required")
        if request.get("network") and network.endswith(".json"):
            raise RequestRejected("bad_request: give the network name, not the file name")

        return {"base": base, "network": network}

    def _context(self, intake: dict) -> ProbeContext:
        gate = ConsentGate(
            responder=self.responder,
            allow_policy=self.peer_policy,
            require=self.require_consent,
            network=intake["network"],
        )
        transport = self.transport_factory()
        return ProbeContext(
            base_url=intake["base"],
            network_name=intake["network"],
            transport=transport,
            consent=gate,
            budget=self.budget,
            clock=self.clock,
            limits=self.limits,
            caller=self.caller,
            links=self.links,
            fixtures_root=self.fixtures_root,
            transport_factory=self.transport_factory,
        )

    @staticmethod
    def _redact(results: list[ProbeResult]) -> list[dict]:
        def clean(text: str | None) -> str | None:
            if text is None:
                return None
            return _CONTROL.sub(" ", text)[:240]

        return [
            {
                "id": result.id,
                "status": result.status,
                "ms": result.ms,
                "reason": clean(result.reason),
                "evidence_sha256": canonical_sha256(result.evidence),
            }
            for result in results
        ]

    @staticmethod
    def _summarize(payload: list[dict]) -> str:
        counts = {"pass": 0, "fail": 0, "skip": 0}
        for check in payload:
            counts[check["status"]] = counts.get(check["status"], 0) + 1
        total = len(payload)
        if counts["fail"]:
            verdict = f"{counts['fail']} of {total} checks failed"
        elif counts["skip"]:
            verdict = f"{counts['pass']} of {total} checks passed, {counts['skip']} could not be run"
        else:
            verdict = f"all {total} checks passed"
        failures = [f"{check['id']}: {check['reason']}" for check in payload if check["status"] == "fail"]
        lines = [f"Verdict: {verdict}."]
        lines.extend(failures)
        return "\n".join(lines)

    def _step(self, agent: str, action: str, payload: Any, fn: Callable[[Any], Any]) -> Any:
        before = canonical_sha256(payload)
        try:
            output = fn(payload)
        except RequestRejected as error:
            self._trace(agent, action, agent, {"input_sha256": before}, {"rejected": error.reason})
            raise
        self._trace(
            agent, action, agent,
            {"input_sha256": before},
            {"output_sha256": canonical_sha256(output)},
        )
        return output

    def _trace(self, agent: str, action: str, target: str, inputs: dict, outputs: dict) -> None:
        self.trace.append(
            {
                "step": len(self.trace) + 1,
                "agent": agent,
                "action": action,
                "target": target,
                "input": inputs,
                "output": outputs,
                "at_ms": self.clock.now_ms(),
            }
        )


def describe_budget(limit: Limits) -> str:
    return (
        f"depth {limit.depth}, agent calls {limit.agent_calls}, "
        f"remote calls {limit.remote_calls}, {limit.seconds}s total"
    )
