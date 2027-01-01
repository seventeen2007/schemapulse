import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class CommandTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "schemapulse", *map(str, args)],
                              cwd=ROOT, text=True, capture_output=True)

    def test_fixture_json_nonzero(self):
        run = self.run_cli("examples/old.json", "examples/new.json", "--format", "json")
        self.assertEqual(run.returncode, 1, run.stderr)
        data = json.loads(run.stdout)
        self.assertEqual(data["summary"], {"breaking": 2, "compatible": 2, "ambiguous": 1})

    def test_fixture_markdown(self):
        run = self.run_cli("examples/old.json", "examples/new.json")
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertIn("# SchemaPulse compatibility report", run.stdout)
        self.assertIn("property-required", run.stdout)

    def test_same_contract(self):
        run = self.run_cli("examples/old.json", "examples/old.json")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("No reported changes", run.stdout)

    def test_nonexistent_input(self):
        run = self.run_cli("does-not-exist.json", "examples/new.json")
        self.assertEqual(run.returncode, 2)
        self.assertIn("SchemaPulse:", run.stderr)

    def test_options_and_refuse_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / "old.json"
            new = Path(tmp) / "new.json"
            result = Path(tmp) / "report.json"
            old.write_text('{"type":"string"}', encoding="utf-8")
            new.write_text('{"type":"string","title":"updated"}', encoding="utf-8")
            run = self.run_cli(old, new, "--format", "json", "--output", result)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(json.loads(result.read_text())["summary"]["ambiguous"], 1)
            run = self.run_cli(old, new, "--fail-on-ambiguous")
            self.assertEqual(run.returncode, 1)
            run = self.run_cli(old, new, "--output", old)
            self.assertEqual(run.returncode, 2)
            self.assertEqual(old.read_text(), '{"type":"string"}')

    def test_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / "old.json"
            old.write_text('not JSON', encoding="utf-8")
            run = self.run_cli(old, "examples/new.json")
            self.assertEqual(run.returncode, 2)
            self.assertIn("SchemaPulse:", run.stderr)
