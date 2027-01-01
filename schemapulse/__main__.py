"""CLI entry point: python -m schemapulse."""
import argparse
import json
import sys
from .core import ContractError, load_contract, report

def markdown(result):
    lines = ["# SchemaPulse compatibility report", "",
             "Direction: request (old accepted inputs remain accepted).", "",
             " | ".join(f"{key}: {value}" for key, value in result["summary"].items()), ""]
    if not result["changes"]:
        return "\n".join(lines + ["No reported changes.", ""])
    for item in result["changes"]:
        # Represent untrusted paths as escaped plain Markdown text.
        path = item["path"].replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r")
        path = "".join("\\" + c if c in "`*_<>&[]|#" else c for c in path)
        lines.append(f"- **{item['severity'].upper()}** ({item['code']}) {path}: {item['message']}")
    return "\n".join(lines) + "\n"

def main(argv=None):
    parser = argparse.ArgumentParser(description="Compare two explicit API request contracts.")
    parser.add_argument("old", help="old JSON contract")
    parser.add_argument("new", help="new JSON contract")
    parser.add_argument("--format", choices=("json", "markdown"), default="markdown")
    parser.add_argument("--output", help="write report to file instead of stdout")
    parser.add_argument("--fail-on-ambiguous", action="store_true",
                        help="return 1 if any annotations changed")
    args = parser.parse_args(argv)
    try:
        result = report(load_contract(args.old), load_contract(args.new))
        content = json.dumps(result, ensure_ascii=False, indent=2) + "\n" if args.format == "json" else markdown(result)
        if args.output:
            # Do not overwrite existing inputs or reports.
            with open(args.output, "x", encoding="utf-8") as stream:
                stream.write(content)
        else:
            sys.stdout.write(content)
    except (ContractError, OSError, UnicodeError) as exc:
        print(f"SchemaPulse: {exc}", file=sys.stderr)
        return 2
    return int(result["summary"]["breaking"] > 0 or
               (args.fail_on_ambiguous and result["summary"]["ambiguous"] > 0))

if __name__ == "__main__":
    raise SystemExit(main())
