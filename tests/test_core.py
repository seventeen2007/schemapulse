import tempfile
import unittest
from pathlib import Path
from schemapulse.core import ContractError, compare, load_contract, report, validate

def obj(props=None, required=None, additional=False):
    return {"type": "object", "properties": props or {},
            "required": required or [], "additionalProperties": additional}

S = {"type": "string"}
I = {"type": "integer"}
N = {"type": "number"}

class CompatibilityTests(unittest.TestCase):
    def check(self, a, b, severity, code):
        out = compare(a, b)
        self.assertIn((severity, code), [(c.severity, c.code) for c in out])

    def test_identical(self):
        self.assertEqual(compare(obj({"x": S}), obj({"x": S})), [])

    def test_optional_add(self):
        self.check(obj(), obj({"x": S}), "compatible", "optional-property-added")

    def test_required_add(self):
        self.check(obj(), obj({"x": S}, ["x"]), "breaking", "required-property-added")

    def test_open_required_add(self):
        self.check(obj(additional=True), obj({"x": S}, ["x"], True),
                   "breaking", "required-property-added")

    def test_open_optional_add(self):
        self.check(obj(additional=True), obj({"x": S}, additional=True),
                   "breaking", "open-property-constrained")

    def test_remove_optional(self):
        self.check(obj({"x": S}), obj(), "breaking", "property-removed")

    def test_remove_required(self):
        self.check(obj({"x": S}, ["x"]), obj(), "breaking", "property-removed")

    def test_removed_open(self):
        self.check(obj({"x": S}, ["x"]), obj(additional=True),
                   "compatible", "property-removed")

    def test_required_to_optional(self):
        self.check(obj({"x": S}, ["x"]), obj({"x": S}), "compatible", "property-optional")

    def test_optional_to_required(self):
        self.check(obj({"x": S}), obj({"x": S}, ["x"]), "breaking", "property-required")

    def test_open_to_closed(self):
        self.check(obj(additional=True), obj(), "breaking", "additional-properties-closed")

    def test_closed_to_open(self):
        self.check(obj(), obj(additional=True), "compatible", "additional-properties-opened")

    def test_numeric_widen(self):
        self.check(I, N, "compatible", "scalar-domain-expanded")

    def test_numeric_narrow(self):
        self.check(N, I, "breaking", "scalar-domain-narrowed")

    def test_enum_reorder(self):
        a = {"type": "string", "enum": ["a", "b"]}
        b = {"type": "string", "enum": ["b", "a"]}
        self.assertEqual(compare(a, b), [])

    def test_enum_remove(self):
        self.check({"type": "string", "enum": ["a", "b"]},
                   {"type": "string", "enum": ["a"]}, "breaking", "scalar-domain-narrowed")

    def test_enum_expand(self):
        self.check({"type": "string", "enum": ["a"]},
                   {"type": "string", "enum": ["a", "b"]}, "compatible", "scalar-domain-expanded")

    def test_finite_widen_is_safe(self):
        self.check({"type": "number", "enum": [1, 2.0]}, I,
                   "compatible", "scalar-domain-expanded")

    def test_finite_domain_equivalent(self):
        self.check({"type": "boolean", "enum": [True, False]}, {"type": "boolean"},
                   "compatible", "scalar-representation-changed")

    def test_scalar_null(self):
        self.assertEqual(compare({"type": "null"}, {"type": "null"}), [])

    def test_type_change(self):
        self.check(S, obj(), "breaking", "type-changed")

    def test_nested_path_escape(self):
        a = obj({"a/b~c": {"type": "array", "items": I}})
        b = obj({"a/b~c": {"type": "array", "items": S}})
        self.assertEqual(compare(a, b)[0].path, "/properties/a~1b~0c/items")

    def test_annotation_ambiguous(self):
        self.check(S, {"type": "string", "description": "different"},
                   "ambiguous", "annotation-changed")

    def test_deterministic_order(self):
        a = obj({"z": S, "a": I})
        b = obj({"z": I, "a": S})
        self.assertEqual([c.path for c in compare(a,b)],
                         ["/properties/a", "/properties/z"])

    def test_report_summary(self):
        result = report(obj(), obj({"a": S, "b": I}, ["b"]))
        self.assertEqual(result["summary"], {"breaking": 1, "compatible": 1, "ambiguous": 0})

class ValidationTests(unittest.TestCase):
    def rejects(self, schema):
        with self.assertRaises(ContractError):
            validate(schema)

    def test_unknown_keyword(self):
        self.rejects({"type": "string", "maxLength": 3})

    def test_required_must_exist(self):
        self.rejects(obj({}, ["ghost"]))

    def test_required_duplicate(self):
        self.rejects(obj({"a": S}, ["a", "a"]))

    def test_required_must_be_list(self):
        self.rejects({"type": "object", "required": "x"})

    def test_additional_is_bool(self):
        self.rejects({"type": "object", "additionalProperties": 1})

    def test_enum_empty(self):
        self.rejects({"type": "string", "enum": []})

    def test_enum_wrong_type(self):
        self.rejects({"type": "integer", "enum": [True]})

    def test_enum_numeric_duplicates(self):
        self.rejects({"type": "number", "enum": [1, 1.0]})

    def test_array_requires_items(self):
        self.rejects({"type": "array"})

    def test_type_union_rejected(self):
        self.rejects({"type": ["null", "string"]})

    def test_deep_nesting(self):
        schema = S
        for _ in range(102):
            schema = {"type": "array", "items": schema}
        self.rejects(schema)

    def test_load_duplicate_json_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "d.json"
            p.write_text('{"type":"number","type":"string"}', encoding="utf-8")
            with self.assertRaisesRegex(ContractError, "Duplicate"):
                load_contract(p)

    def test_load_nonfinite(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "d.json"
            p.write_text('{"type":"number","enum":[NaN]}', encoding="utf-8")
            with self.assertRaises(ContractError):
                load_contract(p)
