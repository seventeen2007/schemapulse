# SchemaPulse

**A small, deterministic API request-contract compatibility checker.** Compare the old and new request contract before merging an API change, produce an actionable Markdown review or machine-readable JSON report, and fail a CI job if existing callers could be rejected.

SchemaPulse runs locally with Python 3.10+ and the standard library. No service, account, credentials, or network access is required.

## Quick start

From this repository's root:

```sh
python -m schemapulse examples/old.json examples/new.json
python -m schemapulse examples/old.json examples/new.json --format json
python -m schemapulse examples/old.json examples/new.json --format markdown --output review.md
python -m unittest discover -s tests -v
```

The sample intentionally fails its compatibility gate (exit code 1). It models an order API where express delivery was removed, line-item notes became required, quantity was widened from integer to number, an optional coupon field was added, and a SKU description changed.

| Severity | Count | Meaning |
| --- | ---: | --- |
| Breaking | 2 | At least one previously valid input is rejected |
| Compatible | 2 | Accepted request space grows |
| Ambiguous | 1 | Annotation changed; human semantic review needed |

Reports from an actual sample run are included in [Markdown](examples/sample-report.md) and [JSON](examples/sample-report.json).

Exit codes: **0** no breaking changes; **1** one or more breaking changes; **2** bad input, unsupported contract, file error or CLI misuse. Pass `--fail-on-ambiguous` to treat annotation changes as failing too. Output files are created exclusively: existing paths are not overwritten.

## Supported contract dialect

This is a deliberately small **JSON Schema-like dialect**, not a general JSON Schema validator. Only the following keys are accepted. Every schema node has exactly one explicit `type`.

| Type | Additional supported keys |
| --- | --- |
| `object` | `properties` (name-to-schema map), `required` (unique declared property names), `additionalProperties` (boolean) |
| `array` | `items` (one mandatory nested schema) |
| `string`, `number`, `integer`, `boolean`, `null` | `enum` (optional non-empty, unique finite scalar values matching the type) |
| Every type | `title`, `description`, `format` (optional string annotations; not validators) |

**Objects are closed by default** (`additionalProperties: false`), which differs from standard JSON Schema. Omitted `properties` and `required` mean empty maps/lists. Explicitly setting `additionalProperties: true` allows arbitrary undeclared fields. An integer is a number without a fractional component; booleans are not numbers.

Example:

```json
{
  "type": "object",
  "properties": {
    "sku": {"type": "string"},
    "quantity": {"type": "integer"},
    "priority": {"type": "string", "enum": ["normal", "urgent"]}
  },
  "required": ["sku", "quantity"],
  "additionalProperties": false
}
```

Unsupported keys and malformed nodes are rejected rather than ignored. In particular, no `$ref`, `$schema`, union types, `allOf`, `oneOf`, `anyOf`, constraints such as `minLength`, pattern properties, tuple arrays, request/response OpenAPI wrappers, or conditionals. Maximum nested schema depth: 100. Numeric literals are read with Python's numeric representation; this is not a tool for arbitrary-precision numeric boundary analysis. Enum values are scalar only.

## Compatibility direction

The checker assumes an **API request** contract: every request accepted by the old version should still be accepted by the new one. It does **not** assess response contracts (whose compatibility direction may differ), authentication, route/method changes, or server-side behavior.

- Adding an optional property to a closed object is compatible; requiring a new property is breaking.
- Removing an accepted property from a new closed object is breaking, even if previously optional. Removing it into a new open object is compatible.
- In an open object an undeclared name was unrestricted. Defining that name with a type now constrains callers, hence breaking even when optional.
- Narrowing a scalar domain (including enum changes) is breaking; expanding is compatible. Finite domains are compared by value, so reordering enum entries doesn't produce a finding.
- Array item contracts are compared recursively.
- Annotation edits are marked ambiguous because validation is unchanged but intent may differ.
- Reports use deterministic, RFC 6901-style escaped paths (`/` marks the root in the report).

This check intentionally analyzes the accepted payload domain rather than promising that a real API behaves equivalently. Run application-level integration tests as well.

## Architecture

```
Old + new JSON
      |
 Strict parse and validate (core.load_contract)
      |
 Recursive domain comparison (core.compare)
      |
  sorted Change records -> summary
      |
 Markdown / JSON report + CI exit status
```

- `schemapulse/core.py`: strict parser, schema validation, scalar domain inclusion, recursive comparator.
- `schemapulse/__main__.py`: CLI, report rendering, exclusive output-file creation and exit codes.
- `tests/`: unit and real CLI subprocess tests.
- `.github/workflows/test.yml`: Python 3.10 and 3.12 test matrix for GitHub Actions.

## Verified locally

Python 3.12.16, Linux: **44/44 automated tests passing**, including six CLI subprocess tests. Tests cover nested comparison, escaped paths, malformed schemas, numeric/boolean distinctions, compatibility rules and CLI exit codes, JSON and Markdown output, and output overwrite protection. The included CI workflow was prepared but not itself run on GitHub in this local build.

## Development context and license

An original independent portfolio project developed with AI-assisted implementation and local automated checks. All included examples are synthetic, not client data; none of the project is presented as commercial client work.

MIT licensed. See [LICENSE](LICENSE).
