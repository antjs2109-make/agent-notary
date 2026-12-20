import unittest

from notary.schema import validate_instance, validate_schema


class SchemaValidationTests(unittest.TestCase):
    def test_accepts_a_normal_object_schema(self):
        schema = {
            "type": "object",
            "properties": {"question": {"type": "string", "minLength": 1}},
            "required": ["question"],
            "additionalProperties": False,
        }
        self.assertEqual(validate_schema(schema), [])

    def test_rejects_unknown_type_name(self):
        self.assertTrue(validate_schema({"type": "text"}))

    def test_rejects_properties_that_are_not_an_object(self):
        self.assertTrue(validate_schema({"type": "object", "properties": []}))

    def test_rejects_required_that_is_not_a_list_of_strings(self):
        self.assertTrue(validate_schema({"type": "object", "required": [1, 2]}))

    def test_rejects_invalid_items(self):
        self.assertTrue(validate_schema({"type": "array", "items": 5}))

    def test_ignores_unknown_keywords_for_interoperability(self):
        self.assertEqual(validate_schema({"type": "string", "x-ui-hint": "wide"}), [])

    def test_rejects_empty_enum(self):
        self.assertTrue(validate_schema({"enum": []}))

    def test_instance_requires_declared_fields(self):
        schema = {"type": "object", "properties": {"a": {"type": "string"}}, "required": ["a"]}
        self.assertTrue(validate_instance({}, schema))

    def test_instance_rejects_additional_fields(self):
        schema = {"type": "object", "properties": {"a": {"type": "string"}}, "additionalProperties": False}
        self.assertTrue(validate_instance({"a": "x", "b": "y"}, schema))

    def test_instance_type_checks_integers_not_booleans(self):
        # JSON Schema: a boolean is not an integer.
        self.assertTrue(validate_instance(True, {"type": "integer"}))
        self.assertEqual(validate_instance(3, {"type": "integer"}), [])
        self.assertTrue(validate_instance(True, {"type": "string"}))

    def test_instance_enum_and_pattern(self):
        self.assertTrue(validate_instance("b", {"type": "string", "enum": ["a"]}))
        self.assertTrue(validate_instance("abc", {"type": "string", "pattern": "^[0-9]+$"}))
        self.assertEqual(validate_instance("42", {"type": "string", "pattern": "^[0-9]+$"}), [])

    def test_instance_bounds(self):
        self.assertTrue(validate_instance(3, {"type": "integer", "minimum": 5}))
        self.assertEqual(validate_instance(5, {"type": "integer", "minimum": 5}), [])


if __name__ == "__main__":
    unittest.main()
