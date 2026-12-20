import unittest

from notary.canonical import canonical_bytes, canonical_json, canonical_sha256, sha256_hex


class CanonicalJsonTests(unittest.TestCase):
    def test_sorts_keys_and_drops_whitespace(self):
        self.assertEqual(canonical_json({"b": 1, "a": [1, 2]}), '{"a":[1,2],"b":1}')

    def test_key_order_does_not_change_the_digest(self):
        first = {"b": {"y": 2, "x": 1}, "a": "값"}
        second = {"a": "값", "b": {"x": 1, "y": 2}}
        self.assertEqual(canonical_sha256(first), canonical_sha256(second))

    def test_keeps_utf8_characters_unescaped(self):
        self.assertIn("값", canonical_json({"a": "값"}))
        self.assertNotIn("\\u", canonical_json({"a": "값"}))

    def test_sha256_of_empty_string_is_the_known_digest(self):
        self.assertEqual(
            sha256_hex(""),
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        )

    def test_bytes_and_text_hash_alike(self):
        self.assertEqual(sha256_hex("abc"), sha256_hex(b"abc"))

    def test_rejects_nan(self):
        with self.assertRaises(ValueError):
            canonical_json({"a": float("nan")})

    def test_canonical_bytes_is_utf8(self):
        self.assertEqual(canonical_bytes({"a": "값"}), '{"a":"값"}'.encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
