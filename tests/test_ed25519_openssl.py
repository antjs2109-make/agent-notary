import subprocess
import unittest

from notary import ed25519
from tests.support import TempDirMixin, openssl_available


@unittest.skipUnless(openssl_available(), "openssl is not installed")
class OpenSslCrossCheckTests(TempDirMixin, unittest.TestCase):
    """Proves the pure-Python Ed25519 interoperates with a reference implementation."""

    def _keypair(self):
        private_pem = self.tmp / "key.pem"
        public_pem = self.tmp / "pub.pem"
        subprocess.run(
            ["openssl", "genpkey", "-algorithm", "ed25519", "-out", str(private_pem)],
            check=True, capture_output=True,
        )
        subprocess.run(
            ["openssl", "pkey", "-in", str(private_pem), "-pubout", "-out", str(public_pem)],
            check=True, capture_output=True,
        )
        der = subprocess.run(
            ["openssl", "pkey", "-pubin", "-in", str(public_pem), "-outform", "DER"],
            check=True, capture_output=True,
        ).stdout
        return private_pem, public_pem, der[-32:]

    def test_signatures_interoperate_both_ways(self):
        private_pem, public_pem, public_key = self._keypair()
        message = b"receipt payload for cross-check"
        message_path = self.tmp / "message.bin"
        message_path.write_bytes(message)

        # OpenSSL signs, we verify.
        openssl_signature = self.tmp / "openssl.sig"
        subprocess.run(
            ["openssl", "pkeyutl", "-sign", "-inkey", str(private_pem), "-rawin",
             "-in", str(message_path), "-out", str(openssl_signature)],
            check=True, capture_output=True,
        )
        self.assertTrue(ed25519.verify(public_key, message, openssl_signature.read_bytes()))

        # We sign with our own key, OpenSSL verifies.
        seed = bytes(range(32))
        our_public = ed25519.derive_public_key(seed)
        our_signature = self.tmp / "ours.sig"
        our_signature.write_bytes(ed25519.sign(seed, message))
        our_pem = self.tmp / "ours.pem"
        # Wrap the raw public key in a SubjectPublicKeyInfo so OpenSSL can read it.
        prefix = bytes.fromhex("302a300506032b6570032100")
        der = prefix + our_public
        subprocess.run(
            ["openssl", "pkey", "-pubin", "-inform", "DER", "-in", "/dev/stdin", "-out", str(our_pem)],
            input=der, check=True, capture_output=True,
        )
        result = subprocess.run(
            ["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(our_pem), "-rawin",
             "-in", str(message_path), "-sigfile", str(our_signature)],
            capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr.decode())


if __name__ == "__main__":
    unittest.main()
