"""End-to-end CLI tests."""

from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from registry.cli import main

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestCLI(unittest.TestCase):
    def test_validate_json_command(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["--root", str(REPO_ROOT), "validate", "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["assets_checked"], 4)
        self.assertEqual(payload["errors"], [])

    def test_test_json_command(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["--root", str(REPO_ROOT), "test", "--json"])
        self.assertEqual(code, 0)
        results = json.loads(buf.getvalue())
        self.assertEqual(len(results), 4)
        self.assertTrue(all(r["passed_gate"] for r in results))

    def test_inspect_command(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["--root", str(REPO_ROOT), "inspect", "buying-signal-triager"])
        self.assertEqual(code, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["risk_tier"], "medium")
        self.assertTrue(data["eval_result"]["passed_gate"])

    def test_check_command(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["--root", str(REPO_ROOT), "check"])
        self.assertEqual(code, 0)
        self.assertIn("[PASS] Validation", buf.getvalue())
        self.assertIn("[PASS] Eval gates", buf.getvalue())
        self.assertIn("[PASS] Catalog freshness", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
