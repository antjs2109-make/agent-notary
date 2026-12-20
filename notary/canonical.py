"""Canonical JSON and hashing.

Every hash in a receipt, every evidence digest and the signature payload use
exactly one serialization rule:

    json.dumps(value, sort_keys=True, separators=(",", ":"),
               ensure_ascii=False, allow_nan=False)

encoded as UTF-8. A third party can therefore recompute any digest in this
repository with four lines of Python, or with the published
``canonical_sha256`` tool of the notary site.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

__all__ = ["canonical_json", "canonical_bytes", "sha256_hex", "canonical_sha256"]


def canonical_json(value: Any) -> str:
    """Serialize ``value`` with sorted keys, no whitespace, UTF-8 preserved."""
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def canonical_bytes(value: Any) -> bytes:
    return canonical_json(value).encode("utf-8")


def sha256_hex(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def canonical_sha256(value: Any) -> str:
    return sha256_hex(canonical_bytes(value))
