"""The JSON Schema subset used by the notary.

The specification requires callable agents and tools to expose JSON
Schema-compatible inputs and says structured outputs SHOULD declare schemas.
The notary therefore has to do two things without pulling in a full validator:

* decide whether a declared schema is structurally a JSON Schema (probe P3), and
* validate the arguments the notary itself sends (site actions, tool calls).

``validate_schema`` covers the first, ``validate_instance`` the second. The
supported keyword set is deliberately small and documented; unknown keywords
are ignored rather than rejected, because the profile asks for compatibility
with JSON Schema, not for one particular validator's strictness.
"""

from __future__ import annotations

import re
from typing import Any

__all__ = ["validate_schema", "validate_instance", "SCHEMA_KEYWORDS"]

_TYPES = {"object", "array", "string", "number", "integer", "boolean", "null"}

SCHEMA_KEYWORDS = {
    "$schema", "$id", "$ref", "$comment",
    "title", "description", "default", "examples", "deprecated", "readOnly",
    "type", "const", "enum",
    "properties", "required", "additionalProperties", "patternProperties",
    "propertyNames", "minProperties", "maxProperties", "dependentRequired",
    "items", "prefixItems", "additionalItems", "minItems", "maxItems",
    "uniqueItems", "contains",
    "minLength", "maxLength", "pattern", "format",
    "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf",
    "oneOf", "anyOf", "allOf", "not", "if", "then", "else",
    "definitions", "$defs",
}


def _type_ok(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return False


def validate_schema(schema: Any, path: str = "$") -> list[str]:
    """Return a list of structural problems; empty means a usable schema."""
    errors: list[str] = []
    if not isinstance(schema, dict):
        return [f"{path}: a schema must be a JSON object, got {type(schema).__name__}"]

    declared = schema.get("type")
    if declared is not None:
        candidates = declared if isinstance(declared, list) else [declared]
        if not candidates:
            errors.append(f"{path}.type: empty type list")
        for candidate in candidates:
            if not isinstance(candidate, str) or candidate not in _TYPES:
                errors.append(f"{path}.type: {candidate!r} is not a JSON Schema type")

    properties = schema.get("properties")
    if properties is not None:
        if not isinstance(properties, dict):
            errors.append(f"{path}.properties: must be an object")
        else:
            for key, sub in properties.items():
                errors.extend(validate_schema(sub, f"{path}.properties.{key}"))

    required = schema.get("required")
    if required is not None:
        if not isinstance(required, list) or not all(isinstance(x, str) for x in required):
            errors.append(f"{path}.required: must be a list of strings")
        elif len(set(required)) != len(required):
            errors.append(f"{path}.required: duplicate names")

    items = schema.get("items")
    if items is not None:
        if isinstance(items, list):
            for index, sub in enumerate(items):
                errors.extend(validate_schema(sub, f"{path}.items[{index}]"))
        else:
            errors.extend(validate_schema(items, f"{path}.items"))

    additional = schema.get("additionalProperties")
    if additional is not None and not isinstance(additional, bool):
        errors.extend(validate_schema(additional, f"{path}.additionalProperties"))

    enum = schema.get("enum")
    if enum is not None:
        if not isinstance(enum, list):
            errors.append(f"{path}.enum: must be a list")
        elif not enum:
            errors.append(f"{path}.enum: must not be empty")

    for combinator in ("oneOf", "anyOf", "allOf"):
        branches = schema.get(combinator)
        if branches is not None:
            if not isinstance(branches, list) or not branches:
                errors.append(f"{path}.{combinator}: must be a non-empty list")
            else:
                for index, sub in enumerate(branches):
                    errors.extend(validate_schema(sub, f"{path}.{combinator}[{index}]"))

    ref = schema.get("$ref")
    if ref is not None and not isinstance(ref, str):
        errors.append(f"{path}.$ref: must be a string")

    for numeric in ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf"):
        value = schema.get(numeric)
        if value is not None and not isinstance(value, (int, float)):
            errors.append(f"{path}.{numeric}: must be a number")

    for bounded in ("minLength", "maxLength", "minItems", "maxItems", "minProperties", "maxProperties"):
        value = schema.get(bounded)
        if value is not None and (not isinstance(value, int) or isinstance(value, bool) or value < 0):
            errors.append(f"{path}.{bounded}: must be a non-negative integer")

    return errors


def validate_instance(instance: Any, schema: Any, path: str = "$") -> list[str]:
    """Validate ``instance`` against the supported subset of ``schema``."""
    errors: list[str] = []
    if not isinstance(schema, dict):
        return [f"{path}: schema is not an object"]

    declared = schema.get("type")
    if declared is not None:
        candidates = declared if isinstance(declared, list) else [declared]
        if not any(_type_ok(instance, candidate) for candidate in candidates if isinstance(candidate, str)):
            return [f"{path}: expected {' or '.join(map(str, candidates))}, got {type(instance).__name__}"]

    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: must equal {schema['const']!r}")

    enum = schema.get("enum")
    if isinstance(enum, list) and instance not in enum:
        errors.append(f"{path}: must be one of {enum!r}")

    if isinstance(instance, dict):
        properties = schema.get("properties") or {}
        for name in schema.get("required") or []:
            if name not in instance:
                errors.append(f"{path}: missing required field '{name}'")
        for name, value in instance.items():
            if name in properties:
                errors.extend(validate_instance(value, properties[name], f"{path}.{name}"))
            else:
                additional = schema.get("additionalProperties", True)
                if additional is False:
                    errors.append(f"{path}: unexpected field '{name}'")
                elif isinstance(additional, dict):
                    errors.extend(validate_instance(value, additional, f"{path}.{name}"))

    if isinstance(instance, list):
        items = schema.get("items")
        if isinstance(items, dict):
            for index, value in enumerate(instance):
                errors.extend(validate_instance(value, items, f"{path}[{index}]"))
        if isinstance(schema.get("minItems"), int) and len(instance) < schema["minItems"]:
            errors.append(f"{path}: fewer than {schema['minItems']} items")
        if isinstance(schema.get("maxItems"), int) and len(instance) > schema["maxItems"]:
            errors.append(f"{path}: more than {schema['maxItems']} items")

    if isinstance(instance, str):
        if isinstance(schema.get("minLength"), int) and len(instance) < schema["minLength"]:
            errors.append(f"{path}: shorter than {schema['minLength']}")
        if isinstance(schema.get("maxLength"), int) and len(instance) > schema["maxLength"]:
            errors.append(f"{path}: longer than {schema['maxLength']}")
        pattern = schema.get("pattern")
        if isinstance(pattern, str) and re.search(pattern, instance) is None:
            errors.append(f"{path}: does not match {pattern!r}")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if isinstance(schema.get("minimum"), (int, float)) and instance < schema["minimum"]:
            errors.append(f"{path}: below minimum {schema['minimum']}")
        if isinstance(schema.get("maximum"), (int, float)) and instance > schema["maximum"]:
            errors.append(f"{path}: above maximum {schema['maximum']}")

    return errors
