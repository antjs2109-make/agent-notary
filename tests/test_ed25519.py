import unittest

from notary import ed25519
from notary.receipt import b64url_decode, b64url_encode

# RFC 8032, section 7.1
VECTORS = [
    (
        "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",
        "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a",
        "",
        "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
        "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b",
    ),
    (
        "4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb",
        "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c",
        "72",
        "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da"
        "085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00",
    ),
]


class Ed25519VectorTests(unittest.TestCase):
    def test_rfc8032_vectors(self):
        for seed_hex, public_hex, message_hex, signature_hex in VECTORS:
            with self.subTest(seed=seed_hex[:8]):
                seed = bytes.fromhex(seed_hex)
                message = bytes.fromhex(message_hex)
                self.assertEqual(ed25519.derive_public_key(seed).hex(), public_hex)
                signature = ed25519.sign(seed, message)
                self.assertEqual(signature.hex(), signature_hex)
                self.assertTrue(ed25519.verify(bytes.fromhex(public_hex), message, signature))

    def test_signature_is_deterministic(self):
        seed = bytes(range(32))
        self.assertEqual(ed25519.sign(seed, b"hello"), ed25519.sign(seed, b"hello"))

    def test_tampered_message_fails(self):
        seed = bytes(range(32))
        public = ed25519.derive_public_key(seed)
        signature = ed25519.sign(seed, b"amount=10")
        self.assertFalse(ed25519.verify(public, b"amount=11", signature))

    def test_wrong_key_fails(self):
        signature = ed25519.sign(bytes(range(32)), b"hello")
        other = ed25519.derive_public_key(bytes(range(1, 33)))
        self.assertFalse(ed25519.verify(other, b"hello", signature))

    def test_flipped_signature_bit_fails(self):
        seed = bytes(range(32))
        public = ed25519.derive_public_key(seed)
        signature = bytearray(ed25519.sign(seed, b"hello"))
        signature[5] ^= 0x01
        self.assertFalse(ed25519.verify(public, b"hello", bytes(signature)))

    def test_wrong_lengths_are_rejected(self):
        self.assertFalse(ed25519.verify(b"short", b"message", b"sig"))
        with self.assertRaises(ValueError):
            ed25519.sign(b"short", b"message")

    def test_base64url_roundtrip(self):
        data = bytes(range(32))
        self.assertEqual(b64url_decode(b64url_encode(data)), data)
        self.assertNotIn("=", b64url_encode(data))


if __name__ == "__main__":
    unittest.main()
