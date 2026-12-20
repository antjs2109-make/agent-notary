"""Consent before contact.

The profile is explicit: an interactive runtime must identify the external origin
and the purpose of the contact and obtain the user's approval before each third
party contact, and a remembered approval is scoped to that origin for the
session. The notary implements exactly that, with the decision supplied by a
scripted responder in tests and by a dialog in the browser demo.

Every attempt is recorded, including the refusals, because "we did not contact
that origin" is itself part of what a receipt reports.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterable

__all__ = [
    "ConsentRequest",
    "ConsentDenied",
    "OriginNotAllowed",
    "ConsentGate",
    "scripted_responder",
]


class ConsentDenied(Exception):
    def __init__(self, origin: str) -> None:
        self.origin = origin
        super().__init__(f"consent denied for {origin}")


class OriginNotAllowed(Exception):
    """The peer policy of the notary network does not list this origin."""

    def __init__(self, origin: str, allow: Iterable[str]) -> None:
        self.origin = origin
        self.allow = list(allow)
        super().__init__(f"{origin} is not listed in peer_policy.allow")


@dataclass(frozen=True)
class ConsentRequest:
    origin: str
    purpose: str
    fields: tuple[str, ...] = ()
    network: str | None = None

    def as_dict(self) -> dict:
        return {
            "origin": self.origin,
            "purpose": self.purpose,
            "fields": list(self.fields),
            "network": self.network,
        }


@dataclass
class ConsentDecision:
    request: ConsentRequest
    approved: bool
    remembered: bool = False

    def as_dict(self) -> dict:
        return {**self.request.as_dict(), "approved": self.approved, "remembered": self.remembered}


@dataclass
class ConsentGate:
    """Asks once per origin per session, and refuses origins outside policy."""

    responder: Callable[[ConsentRequest], bool]
    allow_policy: list[str] | None = None
    require: bool = True
    network: str | None = None
    _approved: set[str] = field(default_factory=set)
    _denied: set[str] = field(default_factory=set)
    decisions: list[ConsentDecision] = field(default_factory=list)

    def ensure(self, origin: str, purpose: str, fields: Iterable[str] = ()) -> str:
        """Return ``"remembered"`` or ``"approved"``; raise on refusal."""
        if origin in self._denied:
            raise ConsentDenied(origin)
        if origin in self._approved:
            self.decisions.append(
                ConsentDecision(ConsentRequest(origin, purpose, tuple(fields), self.network), True, remembered=True)
            )
            return "remembered"

        if self.allow_policy is not None and origin not in {item.rstrip('/') for item in self.allow_policy}:
            raise OriginNotAllowed(origin, self.allow_policy)

        request = ConsentRequest(origin=origin, purpose=purpose, fields=tuple(fields), network=self.network)
        approved = True if not self.require else bool(self.responder(request))
        self.decisions.append(ConsentDecision(request, approved))
        if not approved:
            self._denied.add(origin)
            raise ConsentDenied(origin)
        self._approved.add(origin)
        return "approved"

    # -- reporting --------------------------------------------------------
    @property
    def contacted_origins(self) -> list[str]:
        return sorted(self._approved)

    def as_list(self) -> list[dict]:
        return [decision.as_dict() for decision in self.decisions]


def scripted_responder(answer: str | bool) -> Callable[[ConsentRequest], bool]:
    """A responder for replays and tests: ``"approve"``, ``"deny"`` or a bool."""
    if isinstance(answer, bool):
        return lambda _request: answer
    answer = answer.lower()
    if answer in ("approve", "allow", "yes", "once"):
        return lambda _request: True
    if answer in ("deny", "refuse", "no"):
        return lambda _request: False
    raise ValueError(f"unknown consent answer: {answer!r}")
