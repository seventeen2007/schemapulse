"""Strict subset parser and compatibility comparison."""
from __future__ import annotations
from dataclasses import dataclass, asdict
import json
import math
from pathlib import Path
from typing import Any

TYPES = {"object", "array", "string", "number", "integer", "boolean", "null"}
ANNOTATIONS = {"title", "description", "format"}

class ContractError(ValueError):
    """Invalid or unsupported contract."""

def pointer(path: str, key: str) -> str:
    return path + "/" + key.replace("~", "~0").replace("/", "~1")

def err(path: str, msg: str) -> None:
    raise ContractError(f"{path or '/'}: {msg}")

def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ContractError(f"Duplicate JSON object key: {key!r}")
        result[key] = value
    return result

def _invalid_constant(value):
    raise ContractError(f"Non-finite numeric constant: {value}")

def load_contract(path: str | Path) -> dict:
    try:
        with open(path, encoding="utf-8") as stream:
            value = json.load(stream, object_pairs_hook=_pairs,
                              parse_constant=_invalid_constant)
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ContractError(f"{path}: {exc}") from exc
    try:
        validate(value)
    except RecursionError as exc:
        raise ContractError("Contract exceeds supported nesting depth") from exc
    return value

def scalar_tag(value: Any) -> str:
    if value is None:
        return "null"
    if type(value) is bool:
        return "boolean"
    if isinstance(value, str):
        return "string"
    if type(value) is int:
        return "integer"
    if type(value) is float and math.isfinite(value):
        return "integer" if value.is_integer() else "number"
    return "unsupported"

def accepts_type(kind: str, value: Any) -> bool:
    actual = scalar_tag(value)
    return actual == kind or (kind == "number" and actual == "integer")

def scalar_key(value: Any):
    kind = scalar_tag(value)
    if kind in ("number", "integer"):
        return ("numeric", value)
    return (kind, value)

def validate(schema: Any, path: str = "", depth: int = 0) -> None:
    if depth > 100:
        err(path, "maximum nesting depth (100) exceeded")
    if not isinstance(schema, dict):
        err(path, "expected a schema object")
    kind = schema.get("type")
    if not isinstance(kind, str) or kind not in TYPES:
        err(pointer(path, "type"), "expected exactly one supported type")
    allowed = {"type"} | ANNOTATIONS
    if kind == "object":
        allowed |= {"properties", "required", "additionalProperties"}
    elif kind == "array":
        allowed |= {"items"}
    else:
        allowed |= {"enum"}
    unknown = sorted(set(schema) - allowed)
    if unknown:
        err(path, f"unsupported keys for type {kind}: {', '.join(unknown)}")
    for key in ANNOTATIONS & schema.keys():
        if not isinstance(schema[key], str):
            err(pointer(path, key), "expected a string")
    if kind == "object":
        props = schema.get("properties", {})
        required = schema.get("required", [])
        additional = schema.get("additionalProperties", False)
        if not isinstance(props, dict):
            err(pointer(path, "properties"), "expected an object")
        if not isinstance(required, list) or any(not isinstance(x, str) for x in required):
            err(pointer(path, "required"), "expected an array of strings")
        if len(set(required)) != len(required):
            err(pointer(path, "required"), "duplicate entries")
        if not set(required) <= props.keys():
            err(pointer(path, "required"), "every required property must be declared")
        if type(additional) is not bool:
            err(pointer(path, "additionalProperties"), "expected a boolean")
        for key in sorted(props):
            validate(props[key], pointer(pointer(path, "properties"), key), depth+1)
    elif kind == "array":
        if "items" not in schema:
            err(pointer(path, "items"), "array requires an item schema")
        validate(schema["items"], pointer(path, "items"), depth+1)
    elif "enum" in schema:
        values = schema["enum"]
        if not isinstance(values, list) or not values:
            err(pointer(path, "enum"), "expected a non-empty array")
        if any(not accepts_type(kind, value) for value in values):
            err(pointer(path, "enum"), "values must be finite scalar values matching type")
        if len({scalar_key(x) for x in values}) != len(values):
            err(pointer(path, "enum"), "duplicate values")

@dataclass(frozen=True)
class Change:
    path: str
    severity: str
    code: str
    message: str

def _finite_values(schema):
    """Finite domain for explicit enums, bool, null; else None."""
    if "enum" in schema:
        return schema["enum"]
    if schema["type"] == "null":
        return [None]
    if schema["type"] == "boolean":
        return [False, True]
    return None

def _accepts_scalar(schema, value):
    return accepts_type(schema["type"], value) and (
        "enum" not in schema or scalar_key(value) in {scalar_key(x) for x in schema["enum"]}
    )

def scalar_subset(old, new) -> bool:
    old_values = _finite_values(old)
    if old_values is not None:
        return all(_accepts_scalar(new, x) for x in old_values)
    if _finite_values(new) is not None:
        return False
    return old["type"] == new["type"] or (
        old["type"] == "integer" and new["type"] == "number"
    )

def compare(old: dict, new: dict) -> list[Change]:
    validate(old)
    validate(new)
    changes: list[Change] = []
    def add(path, severity, code, message):
        changes.append(Change(path or "/", severity, code, message))
    def walk(a, b, path):
        for field in sorted(ANNOTATIONS):
            if a.get(field) != b.get(field):
                add(pointer(path, field), "ambiguous", "annotation-changed",
                    f"{field} annotation changed; review semantic intent.")
        ak, bk = a["type"], b["type"]
        containers = {"object", "array"}
        if ak not in containers and bk not in containers:
            if not scalar_subset(a, b):
                add(path, "breaking", "scalar-domain-narrowed",
                    f"New {bk} scalar domain rejects at least one previously valid {ak} value.")
            elif not scalar_subset(b, a):
                add(path, "compatible", "scalar-domain-expanded",
                    f"New {bk} scalar domain accepts all previous values and more.")
            elif ak != bk or ("enum" in a) != ("enum" in b):
                add(path, "compatible", "scalar-representation-changed",
                    "Scalar representation changed but the accepted value domain is unchanged.")
            return
        if ak != bk:
            add(path, "breaking", "type-changed", f"Type changed from {ak} to {bk}.")
            return
        if ak == "array":
            walk(a["items"], b["items"], pointer(path, "items"))
            return
        ap, bp = a.get("properties", {}), b.get("properties", {})
        ar, br = set(a.get("required", [])), set(b.get("required", []))
        ao, bo = a.get("additionalProperties", False), b.get("additionalProperties", False)
        if ao != bo:
            add(pointer(path, "additionalProperties"), "compatible" if bo else "breaking",
                "additional-properties-opened" if bo else "additional-properties-closed",
                "Undeclared properties are now accepted." if bo else
                "Undeclared properties are now rejected.")
        for prop in sorted(set(ap) | set(bp)):
            pp = pointer(pointer(path, "properties"), prop)
            if prop not in ap:
                if prop in br:
                    add(pp, "breaking", "required-property-added",
                        "New mandatory property was not required before.")
                elif ao:
                    add(pp, "breaking", "open-property-constrained",
                        "Previously unrestricted property now has a typed contract.")
                else:
                    add(pp, "compatible", "optional-property-added",
                        "New optional property is accepted.")
                continue
            if prop not in bp:
                add(pp, "compatible" if bo else "breaking", "property-removed",
                    "Property becomes unrestricted rather than rejected." if bo else
                    "Previously accepted property is now forbidden.")
                continue
            if (prop in ar) != (prop in br):
                add(pp, "breaking" if prop in br else "compatible",
                    "property-required" if prop in br else "property-optional",
                    "Previously optional property is now required." if prop in br else
                    "Previously required property is now optional.")
            walk(ap[prop], bp[prop], pp)
    walk(old, new, "")
    return sorted(changes, key=lambda c: (c.path, c.severity, c.code))

def report(old: dict, new: dict) -> dict:
    changes = compare(old, new)
    summary = {severity: sum(c.severity == severity for c in changes)
               for severity in ("breaking", "compatible", "ambiguous")}
    return {"direction": "request", "summary": summary,
            "changes": [asdict(c) for c in changes]}
