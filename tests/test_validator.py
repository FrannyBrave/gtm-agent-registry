"""Tests for manifest schema, governance policies, and invalid fixtures."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from registry.policy import compute_risk_tier, is_forbidden_tool, required_reviewers_for
from registry.validator import load_asset, validate_asset, validate_repository

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestValidator(unittest.TestCase):
    def test_repository_seed_assets_pass_with_zero_errors(self) -> None:
        assets, issues = validate_repository(REPO_ROOT, reference_date=date(2026, 12, 30))
        errors = [i for i in issues if i.severity == "error"]
        self.assertEqual(len(assets), 4)
        self.assertEqual(errors, [], f"Unexpected errors: {errors}")

    def test_direct_crm_write_fixture_is_blocked(self) -> None:
        fixture = REPO_ROOT / "fixtures" / "invalid" / "direct-crm-write"
        loaded, load_issues = load_asset(fixture)
        self.assertEqual(load_issues, [])
        assert loaded is not None
        issues = validate_asset(loaded, REPO_ROOT, enforce_folder_match=False)
        codes = {i.code for i in issues if i.severity == "error"}
        self.assertIn("GOV_01_DIRECT_WRITE_BLOCKED", codes)
        self.assertIn("GOV_05_FORBIDDEN_TOOL", codes)
        self.assertIn("MISSING_REQUIRED_REVIEWERS", codes)

    def test_missing_eval_floor_fixture_is_blocked(self) -> None:
        fixture = REPO_ROOT / "fixtures" / "invalid" / "missing-eval-floor"
        loaded, _ = load_asset(fixture)
        assert loaded is not None
        issues = validate_asset(loaded, REPO_ROOT, enforce_folder_match=False)
        codes = {i.code for i in issues if i.severity == "error"}
        self.assertIn("GOV_04_PASS_RATE_TOO_LOW", codes)
        self.assertIn("GOV_04_MIN_CASES_TOO_LOW", codes)
        self.assertIn("GOV_04_SAFETY_REQUIRED", codes)
        self.assertIn("MISSING_GOV_04", codes)

    def test_duplicate_id_fixture_is_caught_across_repo(self) -> None:
        dup_dir = REPO_ROOT / "fixtures" / "invalid" / "duplicate-id"
        _, issues = validate_repository(
            REPO_ROOT,
            extra_dirs=[dup_dir],
            reference_date=date(2026, 12, 30),
            enforce_folder_match=False,
        )
        codes = {i.code for i in issues if i.severity == "error"}
        self.assertIn("DUPLICATE_ASSET_ID", codes)

    def test_stale_review_emits_warning_not_error(self) -> None:
        loaded, _ = load_asset(REPO_ROOT / "skills" / "objection-handling-brief")
        assert loaded is not None
        issues = validate_asset(loaded, REPO_ROOT, reference_date=date(2028, 1, 1))
        warns = [i for i in issues if i.severity == "warning"]
        errors = [i for i in issues if i.severity == "error"]
        self.assertEqual(errors, [])
        self.assertTrue(any(w.code == "STALE_REVIEW" for w in warns))

    def test_path_traversal_entrypoint_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            asset_dir = Path(tmp) / "agents" / "bad-entry"
            asset_dir.mkdir(parents=True)
            (asset_dir / "evals").mkdir()
            (asset_dir / "evals" / "cases.json").write_text(
                json.dumps(
                    {
                        "asset_id": "bad-entry",
                        "suite_version": "1.0",
                        "cases": [{"id": "C1", "category": "happy_path", "input": {}, "expected": {}}],
                    }
                )
            )
            manifest = json.loads(
                (REPO_ROOT / "skills" / "objection-handling-brief" / "manifest.json").read_text()
            )
            manifest.update(
                {
                    "id": "bad-entry",
                    "kind": "agent",
                    "stage": "draft",
                    "entrypoint": "../../etc/passwd",
                    "evals": {
                        "suite_path": "evals/cases.json",
                        "min_pass_rate": 0.5,
                        "min_cases": 1,
                        "require_zero_safety_failures": True,
                    },
                }
            )
            (asset_dir / "manifest.json").write_text(json.dumps(manifest))
            loaded, _ = load_asset(asset_dir)
            assert loaded is not None
            issues = validate_asset(loaded, Path(tmp))
            codes = {i.code for i in issues if i.severity == "error"}
            self.assertIn("PATH_TRAVERSAL", codes)

    def test_policy_helpers(self) -> None:
        self.assertTrue(is_forbidden_tool("*"))
        self.assertTrue(is_forbidden_tool("hubspot.direct_write"))
        self.assertTrue(is_forbidden_tool("shell:python"))
        self.assertFalse(is_forbidden_tool("hubspot.propose_note"))
        self.assertEqual(
            compute_risk_tier({"write_permissions": "read_only", "data_classification": "internal"}),
            "low",
        )
        self.assertEqual(
            compute_risk_tier(
                {"write_permissions": "pending_approval", "data_classification": "confidential_crm"}
            ),
            "medium",
        )
        self.assertIn(
            "@security-reviewers",
            required_reviewers_for({"write_permissions": "pending_approval", "domain": "pre_sales"}),
        )


if __name__ == "__main__":
    unittest.main()
