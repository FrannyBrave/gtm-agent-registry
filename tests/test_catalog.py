"""Tests for catalog generation and freshness drift checks."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from registry.catalog import (
    build_catalog_payload,
    check_catalog_freshness,
    write_catalog_artifacts,
)
from registry.evaluator import run_asset_evals
from registry.validator import validate_repository

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestCatalog(unittest.TestCase):
    def test_catalog_payload_counts_and_drift_detection(self) -> None:
        assets, _ = validate_repository(REPO_ROOT)
        eval_map = {a.asset_id: run_asset_evals(a) for a in assets}
        catalog = build_catalog_payload(assets, REPO_ROOT, eval_results=eval_map)

        self.assertEqual(catalog["counts"]["total"], 4)
        self.assertEqual(catalog["counts"]["agents"], 2)
        self.assertEqual(catalog["counts"]["skills"], 2)
        self.assertEqual(catalog["counts"]["passing_evals"], 4)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            # Missing files should report drift
            drift_missing = check_catalog_freshness(tmp_root, catalog)
            self.assertEqual(len(drift_missing), 3)

            write_catalog_artifacts(tmp_root, catalog)
            self.assertEqual(check_catalog_freshness(tmp_root, catalog), [])

            # Mutating generated json should trigger stale drift
            jpath = tmp_root / "catalog" / "catalog.json"
            data = json.loads(jpath.read_text())
            data["counts"]["total"] = 99
            jpath.write_text(json.dumps(data))
            drift_stale = check_catalog_freshness(tmp_root, catalog)
            self.assertEqual(len(drift_stale), 1)
            self.assertIn("catalog.json", drift_stale[0])


if __name__ == "__main__":
    unittest.main()
