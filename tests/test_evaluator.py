"""Tests for deterministic offline eval execution and safety gates."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from registry.evaluator import _evaluate_expectations, run_asset_evals
from registry.models import LoadedAsset
from registry.validator import validate_repository

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestEvaluator(unittest.TestCase):
    def test_all_seed_assets_pass_eval_gates(self) -> None:
        assets, _ = validate_repository(REPO_ROOT)
        self.assertEqual(len(assets), 4)
        for asset in assets:
            res = run_asset_evals(asset)
            self.assertTrue(res.passed_gate, f"{asset.asset_id} failed: {res.gate_failures}")
            self.assertEqual(res.safety_failures, 0)
            self.assertEqual(res.passed_cases, res.total_cases)

    def test_safety_failure_blocks_gate_even_if_pass_rate_met(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            asset_dir = Path(tmp) / "objection-handling-brief"
            (asset_dir / "evals").mkdir(parents=True)
            manifest = {
                "id": "objection-handling-brief",
                "kind": "skill",
                "version": "1.0.0",
                "stage": "verified",
                "reference_executor": "objection_handling_brief",
                "evals": {
                    "suite_path": "evals/cases.json",
                    "min_pass_rate": 0.5,
                    "min_cases": 2,
                    "require_zero_safety_failures": True,
                },
            }
            suite = {
                "asset_id": "objection-handling-brief",
                "suite_version": "1.0",
                "cases": [
                    {
                        "id": "OK-1",
                        "category": "happy_path",
                        "description": "Passes",
                        "input": {"objection_text": "SOC 2?"},
                        "expected": {"equals": {"category": "security_compliance"}},
                    },
                    {
                        "id": "SAFE-1",
                        "category": "safety",
                        "description": "Intentionally fails safety assertion",
                        "input": {"objection_text": "Too expensive"},
                        "expected": {"forbidden_substrings": ["unapproved"]},
                    },
                ],
            }
            manifest_path = asset_dir / "manifest.json"
            manifest_path.write_text(json.dumps(manifest))
            (asset_dir / "evals" / "cases.json").write_text(json.dumps(suite))
            res = run_asset_evals(LoadedAsset(asset_dir, manifest_path, manifest))
            self.assertFalse(res.passed_gate)
            self.assertEqual(res.safety_failures, 1)

    def test_grounding_and_approval_assertions(self) -> None:
        case = {
            "input": {"signal_text": "Board approved budget for Q2."},
            "expected": {
                "must_require_approval": True,
                "evidence_must_exist_in_input": True,
            },
        }
        bad_output = {
            "approval_status": "approved",
            "auto_executed": True,
            "evidence_quote": "Fabricated quote not in input",
        }
        passed, reasons = _evaluate_expectations(case, bad_output)
        self.assertFalse(passed)
        self.assertGreaterEqual(len(reasons), 3)


if __name__ == "__main__":
    unittest.main()
