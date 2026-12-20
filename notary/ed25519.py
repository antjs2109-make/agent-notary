"""Ed25519 (RFC 8032), implemented with the Python standard library only.

The notary issues short-lived receipts signed with Ed25519 and publishes the
public key at ``/.well-known/notary-keys.json``. Keeping the implementation
dependency free means the whole verification path can run anywhere Python runs,
which is the point of the receipt: a signature anyone can check offline.

This is a straightforward affine implementation of the RFC 8032 reference
algorithm (Ed25519 = SHA-512 + twisted Edwards curve edwards25519). It is not
constant time; it is used to sign a handful of receipts, not to protect a
long-lived secret on a shared machine. Production deployments should use
libsodium, WebCrypto or ``cryptography``; the byte format is identical.

Known-answer tests against RFC 8032 section 7.1 vectors live in
``tests/test_ed25519.py``; a cross-check against OpenSSL lives in
``tests/test_ed25519_openssl.py``.
"""

from __future__ import annotations

import hashlib

__all__ = [
    "SEED_SIZE",
    "PUBLIC_KEY_SIZE",
    "SIGNATURE_SIZE",
    "derive_public_key",
    "sign",
    "verify",
    "keypair_from_seed",
]

P = 2**255 - 19
L = 2**252 + 27742317777372353535851937790883648493

_D = -121665 * pow(121666, P - 2, P) % P
_SQRT_M1 = pow(2, (P - 1) // 4, P)

SEED_SIZE = 32
PUBLIC_KEY_SIZE = 32
SIGNATURE_SIZE = 64


def _sha512(data: bytes) -> bytes:
    return hashlib.sha512(data).digest()


def _inv(x: int) -> int:
    return pow(x, P - 2, P)


def _xrecover(y: int) -> int:
    xx = (y * y - 1) * _inv(_D * y * y + 1) % P
    x = pow(xx, (P + 3) // 8, P)
    if (x * x - xx) % P != 0:
        x = x * _SQRT_M1 % P
    if x % 2 != 0:
        x = P - x
    return x


_BY = 4 * _inv(5) % P
_BX = _xrecover(_BY)
_B = (_BX, _BY)


def _add(p1: tuple[int, int], p2: tuple[int, int]) -> tuple[int, int]:
    x1, y1 = p1
    x2, y2 = p2
    k = _D * x1 % P * x2 % P * y1 % P * y2 % P
    x3 = (x1 * y2 + x2 * y1) * _inv(1 + k) % P
    y3 = (y1 * y2 + x1 * x2) * _inv(1 - k) % P
    return (x3, y3)


def _scalarmult(point: tuple[int, int], n: int) -> tuple[int, int]:
    """Double-and-add multiplication (non constant time)."""
    result = (0, 1)
    addend = point
    while n > 0:
        if n & 1:
            result = _add(result, addend)
        addend = _add(addend, addend)
        n >>= 1
    return result


def _encode(point: tuple[int, int]) -> bytes:
    x, y = point
    return (y | ((x & 1) << 255)).to_bytes(32, "little")


def _decode(data: bytes) -> tuple[int, int]:
    if len(data) != 32:
        raise ValueError("an Ed25519 point is 32 bytes")
    y = int.from_bytes(data, "little") & ((1 << 255) - 1)
    sign = data[31] >> 7
    if y >= P:
        raise ValueError("point is not on the curve")
    x = _xrecover(y)
    if x & 1 != sign:
        x = P - x
    if (-x * x + y * y - 1 - _D * x * x % P * y * y) % P != 0:
        raise ValueError("point is not on the curve")
    return (x, y)


def _expand(seed: bytes) -> tuple[int, bytes]:
    if len(seed) != SEED_SIZE:
        raise ValueError("an Ed25519 seed is 32 bytes")
    h = _sha512(seed)
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a, h[32:]


def derive_public_key(seed: bytes) -> bytes:
    """Return the 32-byte public key for a 32-byte seed (RFC 8032 5.1.5)."""
    a, _ = _expand(seed)
    return _encode(_scalarmult(_B, a))


def sign(seed: bytes, message: bytes) -> bytes:
    """Return the 64-byte deterministic signature of ``message``."""
    a, prefix = _expand(seed)
    public = _encode(_scalarmult(_B, a))
    r = int.from_bytes(_sha512(prefix + message), "little") % L
    big_r = _encode(_scalarmult(_B, r))
    k = int.from_bytes(_sha512(big_r + public + message), "little") % L
    s = (r + k * a) % L
    return big_r + s.to_bytes(32, "little")


def verify(public_key: bytes, message: bytes, signature: bytes) -> bool:
    """Return True when ``signature`` is a valid Ed25519 signature."""
    if len(public_key) != PUBLIC_KEY_SIZE or len(signature) != SIGNATURE_SIZE:
        return False
    try:
        a_point = _decode(public_key)
        r_point = _decode(signature[:32])
    except ValueError:
        return False
    s = int.from_bytes(signature[32:], "little")
    if s >= L:
        return False
    k = int.from_bytes(_sha512(signature[:32] + public_key + message), "little") % L
    left = _scalarmult(_B, s)
    right = _add(r_point, _scalarmult(a_point, k))
    return left == right


def keypair_from_seed(seed: bytes) -> tuple[bytes, bytes]:
    """Return ``(seed, public_key)`` after validating the seed length."""
    if len(seed) != SEED_SIZE:
        raise ValueError("an Ed25519 seed is 32 bytes")
    return seed, derive_public_key(seed)
