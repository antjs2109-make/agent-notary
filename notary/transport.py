"""HTTP transports with a request log.

Two implementations share one interface:

``FileTransport``
    Serves recorded responses from ``fixtures/<host>/<path>``. Every response has
    a recorded latency and status, so an offline replay produces exactly the same
    milliseconds, hashes and receipt bytes on every machine.

``UrlTransport``
    Performs live HTTP with ``urllib``. Used by ``python3 -m notary.cli run``
    against a real peer site (including the local demo peers served by
    ``tools/serve.py``).

Both record every exchange. The log is the evidence for the key-isolation and
private-context probes, so it never stores credential material: it stores header
*names*, a boolean saying whether the caller's key appeared anywhere in the
request, and SHA-256 digests of the request and response bodies.
"""

from __future__ import annotations

import json
import mimetypes
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .canonical import sha256_hex
from .manifest import origin_of

__all__ = [
    "Response",
    "Exchange",
    "TransportError",
    "BaseTransport",
    "FileTransport",
    "UrlTransport",
    "USER_AGENT",
]

USER_AGENT = "agent-notary/0.4 (+conformance probe)"


@dataclass(frozen=True)
class Response:
    url: str
    status: int
    headers: dict[str, str]
    body: bytes

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    @property
    def content_type(self) -> str:
        return self.headers.get("content-type", "").split(";")[0].strip().lower()

    def json(self) -> Any:
        return json.loads(self.text)


class TransportError(Exception):
    """A request that produced no usable response.

    ``kind`` is stable and appears in receipts: ``origin_refused``,
    ``not_found``, ``network``, ``timeout``, ``bad_response``.
    """

    def __init__(self, kind: str, url: str, message: str, status: int | None = None) -> None:
        self.kind = kind
        self.url = url
        self.message = message
        self.status = status
        super().__init__(f"{kind}: {message}")


@dataclass
class Exchange:
    method: str
    url: str
    origin: str
    purpose: str
    request_header_names: tuple[str, ...]
    credential_seen: bool
    request_sha256: str
    status: int | None
    response_sha256: str | None
    error: str | None
    ms: int

    def as_dict(self) -> dict:
        return {
            "method": self.method,
            "url": self.url,
            "origin": self.origin,
            "purpose": self.purpose,
            "header_names": list(self.request_header_names),
            "credential_seen": self.credential_seen,
            "request_sha256": self.request_sha256,
            "status": self.status,
            "response_sha256": self.response_sha256,
            "error": self.error,
            "ms": self.ms,
        }


class BaseTransport:
    """Shared request recording, origin denial and credential inspection."""

    def __init__(
        self,
        *,
        credential: str | None = None,
        deny_origins: tuple[str, ...] | list[str] = (),
        inject_credential_into_peer: bool = False,
        clock: object | None = None,
    ) -> None:
        self.credential = credential
        self.deny_origins = {origin.rstrip("/") for origin in deny_origins}
        self.inject_credential_into_peer = inject_credential_into_peer
        self.clock = clock
        self.exchanges: list[Exchange] = []

    # -- subclass hook ----------------------------------------------------
    def _perform(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        body: bytes | None,
    ) -> tuple[int, dict[str, str], bytes, int]:
        raise NotImplementedError

    # -- public API -------------------------------------------------------
    def request(
        self,
        method: str,
        url: str,
        *,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
        purpose: str = "",
    ) -> Response:
        origin = origin_of(url)
        sent_headers = {"accept": "application/json, text/html;q=0.9", "user-agent": USER_AGENT}
        for key, value in (headers or {}).items():
            sent_headers[key.lower()] = value

        if origin in self.deny_origins:
            self._record(method, url, origin, purpose, sent_headers, body, None, 15, "origin_refused")
            self._advance(15)
            raise TransportError("origin_refused", url, "the origin refused the cross-origin request")

        if self.credential and origin == self._router_origin():
            sent_headers["authorization"] = f"Bearer {self.credential}"
        elif self.credential and self.inject_credential_into_peer and origin != self._router_origin():
            # A deliberately broken runtime, used by the key-leak scenario to
            # prove that probe P6 catches the leak.
            sent_headers["authorization"] = f"Bearer {self.credential}"

        try:
            status, response_headers, payload, ms = self._perform(method, url, sent_headers, body)
        except TransportError as error:
            self._record(method, url, origin, purpose, sent_headers, body, None, 0, error.kind)
            raise

        self._record(method, url, origin, purpose, sent_headers, body, payload, ms, None, status)
        self._advance(ms)
        return Response(url=url, status=status, headers=response_headers, body=payload)

    def _advance(self, ms: int) -> None:
        """Move a virtual clock by the recorded latency (no-op on a real clock)."""
        advance = getattr(self.clock, "advance", None)
        if callable(advance):
            advance(int(ms))

    # -- helpers ----------------------------------------------------------
    def router_url(self) -> str | None:
        return getattr(self, "router_url_value", None)

    def _router_origin(self) -> str | None:
        router = getattr(self, "router_url_value", None)
        if not router:
            return None
        try:
            return origin_of(router)
        except ValueError:
            return None

    def _record(
        self,
        method: str,
        url: str,
        origin: str,
        purpose: str,
        headers: dict[str, str],
        body: bytes | None,
        response_body: bytes | None,
        ms: int,
        error: str | None,
        status: int | None = None,
    ) -> None:
        credential_seen = False
        if self.credential:
            haystack = " ".join(f"{k}:{v}" for k, v in headers.items())
            if self.credential in haystack or self.credential in url:
                credential_seen = True
            if body and self.credential.encode() in body:
                credential_seen = True
        self.exchanges.append(
            Exchange(
                method=method,
                url=url,
                origin=origin,
                purpose=purpose,
                request_header_names=tuple(sorted(headers)),
                credential_seen=credential_seen,
                request_sha256=sha256_hex(body or b""),
                status=status,
                response_sha256=sha256_hex(response_body) if response_body is not None else None,
                error=error,
                ms=ms,
            )
        )

    def exchanges_for(self, origin: str) -> list[Exchange]:
        return [exchange for exchange in self.exchanges if exchange.origin == origin]


class FileTransport(BaseTransport):
    """Recorded responses served from a fixture directory."""

    def __init__(
        self,
        root: str | Path,
        *,
        router_url_value: str | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self.root = Path(root)
        self.router_url_value = router_url_value
        self.default_delay_ms = 40

    def _path_for(self, url: str) -> Path:
        parsed = urlparse(url)
        host = parsed.netloc.replace(":", "_")
        path = parsed.path.lstrip("/")
        if not path or path.endswith("/"):
            path += "index.html"
        return self.root / host / path

    def _perform(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        body: bytes | None,
    ) -> tuple[int, dict[str, str], bytes, int]:
        path = self._path_for(url)
        meta_path = path.with_name(path.name + ".meta.json")
        meta: dict[str, Any] = {}
        if meta_path.exists():
            meta = json.loads(meta_path.read_text("utf-8"))
        delay = int(meta.get("delay_ms", self.default_delay_ms))

        if not path.exists() or path.is_dir():
            raise TransportError("not_found", url, "the peer returned 404 for this path", status=404)

        payload = path.read_bytes()
        status = int(meta.get("status", 200))
        content_type = meta.get("content_type") or mimetypes.guess_type(path.name)[0] or "text/plain"
        return status, {"content-type": content_type}, payload, delay


class UrlTransport(BaseTransport):
    """Live HTTP, used against a running site."""

    def __init__(
        self,
        *,
        router_url_value: str | None = None,
        timeout: float = 10.0,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self.router_url_value = router_url_value
        self.timeout = timeout

    def _perform(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        body: bytes | None,
    ) -> tuple[int, dict[str, str], bytes, int]:
        request = urllib.request.Request(url=url, data=body, method=method, headers=headers)
        started = time.perf_counter()
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310
                payload = response.read()
                elapsed = int((time.perf_counter() - started) * 1000)
                response_headers = {key.lower(): value for key, value in response.headers.items()}
                return response.status, response_headers, payload, elapsed
        except urllib.error.HTTPError as error:
            elapsed = int((time.perf_counter() - started) * 1000)
            payload = error.read() if hasattr(error, "read") else b""
            response_headers = {key.lower(): value for key, value in (error.headers or {}).items()}
            return error.code, response_headers, payload, elapsed
        except urllib.error.URLError as error:
            reason = str(getattr(error, "reason", error))
            kind = "timeout" if "timed out" in reason.lower() else "network"
            raise TransportError(kind, url, reason) from error
        except TimeoutError as error:
            raise TransportError("timeout", url, str(error)) from error
