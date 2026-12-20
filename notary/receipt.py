"""Signed receipts.

A receipt is the artifact the notary exists to produce: a short statement of what
was checked, when, against which exact bytes, signed so that a person or another
agent can verify it offline. It deliberately expires in 24 hours, because a
check is a statement about a moment, not a certificate of safety.
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone

from . import ISSUER, SPEC
from .budget import Limits
from .canonical import canonical_bytes, canonical_sha256
from .ed25519 import derive_public_key, sign, verify
from .probes import ProbeResult

__all__ = [
    "LIMITATION",
    "b64url_encode",
    "b64url_decode",
    "iso_from_ms",
    "ms_from_iso",
    "build_receipt",
    "sign_receipt",
    "receipt_signing_payload",
    "verify_receipt",
    "keys_document",
    "receipt_digest",
]

LIMITATION = (
    "This receipt states that Notary ran these checks on this subject at this time. "
    "It is not a security guarantee or an endorsement."
)


def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def iso_from_ms(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ms_from_iso(text: str) -> int:
    parsed = datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return int(parsed.timestamp() * 1000)


def build_receipt(
    *,
    subject: dict,
    results: list[ProbeResult],
    summary: dict,
    limits: Limits,
    issued_ms: int,
    ttl_seconds: int = 86_400,
    issuer: str = ISSUER,
    spec: str = SPEC,
) -> dict:
    return {
        "issuer": issuer,
        "spec": spec,
        "verdict": summary["verdict"],
        "subject": subject,
        "checks": [result.as_dict() for result in results],
        "summary": {key: summary[key] for key in ("pass", "fail", "skip", "total")},
        "limits": limits.as_dict(),
        "issued_at": iso_from_ms(issued_ms),
        "expires_at": iso_from_ms(issued_ms + ttl_seconds * 1000),
        "limitation": LIMITATION,
    }


def receipt_signing_payload(receipt: dict) -> bytes:
    unsigned = {key: value for key, value in receipt.items() if key != "sig"}
    return canonical_bytes(unsigned)


def sign_receipt(receipt: dict, seed: bytes, kid: str) -> dict:
    signed = dict(receipt)
    signed["sig"] = {
        "alg": "Ed25519",
        "kid": kid,
        "value": b64url_encode(sign(seed, receipt_signing_payload(receipt))),
    }
    return signed


def verify_receipt(receipt: dict, keys: dict, now_ms: int | None = None, check_expiry: bool = True) -> dict:
    """Verify a receipt against a published keys document.

    Returns ``{"ok": bool, "reason": str, "kid": str|None}``. Never raises for a
    malformed receipt: an unverifiable receipt is a failure, not an exception.
    """
    signature = receipt.get("sig")
    if not isinstance(signature, dict):
        return {"ok": False, "reason": "unsigned: the receipt has no signature", "kid": None}
    kid = signature.get("kid")
    if signature.get("alg") != "Ed25519":
        return {"ok": False, "reason": f"unsupported_alg: {signature.get('alg')!r}", "kid": kid}

    entry = next((key for key in keys.get("keys", []) if key.get("kid") == kid), None)
    if entry is None:
        return {"ok": False, "reason": f"unknown_key: no published key with kid {kid!r}", "kid": kid}

    try:
        public_key = b64url_decode(entry["public_key"])
        signature_bytes = b64url_decode(signature["value"])
    except (KeyError, ValueError, TypeError):
        return {"ok": False, "reason": "malformed_key_or_signature", "kid": kid}

    if not verify(public_key, receipt_signing_payload(receipt), signature_bytes):
        return {"ok": False, "reason": "bad_signature: the receipt was modified after signing", "kid": kid}

    if check_expiry:
        expires_at = receipt.get("expires_at")
        if not isinstance(expires_at, str):
            return {"ok": False, "reason": "missing_expiry", "kid": kid}
        reference = now_ms if now_ms is not None else int(datetime.now(tz=timezone.utc).timestamp() * 1000)
        if ms_from_iso(expires_at) <= reference:
            return {"ok": True, "reason": "expired", "kid": kid, "expired": True}

    return {"ok": True, "reason": "verified", "kid": kid, "expired": False}


def keys_document(seed: bytes, kid: str, created_ms: int) -> dict:
    public_key = derive_public_key(seed)
    encoded = b64url_encode(public_key)
    return {
        "version": 1,
        "issuer": ISSUER,
        "keys": [
            {
                "kid": kid,
                "alg": "Ed25519",
                "public_key": encoded,
                "created": iso_from_ms(created_ms),
                "jwk": {"kty": "OKP", "crv": "Ed25519", "x": encoded},
            }
        ],
    }


def receipt_digest(receipt: dict) -> str:
    """Digest of the whole signed receipt, used to show two runs are identical."""
    return canonical_sha256(receipt)
