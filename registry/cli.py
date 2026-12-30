"""CLI interface for validating, testing, indexing, and checking the registry."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from registry.catalog import (
    build_catalog_payload,
    check_catalog_freshness,
    write_catalog_artifacts,
)
from registry.evaluator import run_asset_evals
from registry.policy import compute_risk_tier, required_reviewers_for
from registry.validator import validate_repository


def _find_repo_root(arg_root: str | None) -> Path:
    return Path(arg_root).resolve() if arg_root else Path.cwd().resolve()


def cmd_validate(args: argparse.Namespace) -> int:
    root = _find_repo_root(args.root)
    assets, issues = validate_repository(root)
    errors = [i for i in issues if i.severity == "error"]
    warnings = [i for i in issues if i.severity == "warning"]

    if args.json:
        print(
            json.dumps(
                {
                    "assets_checked": len(assets),
                    "errors": [i.to_dict() for i in errors],
                    "warnings": [i.to_dict() for i in warnings],
                },
                indent=2,
            )
        )
    else:
        print(f"Validated {len(assets)} asset(s): {len(errors)} error(s), {len(warnings)} warning(s)")
        for issue in issues:
            label = "ERROR" if issue.severity == "error" else "WARN "
            print(f"  [{label}] {issue.asset_path} ({issue.code}): {issue.message}")

    return 1 if errors else 0


def cmd_test(args: argparse.Namespace) -> int:
    root = _find_repo_root(args.root)
    assets, val_issues = validate_repository(root)
    val_errors = [i for i in val_issues if i.severity == "error"]
    if val_errors:
        print(f"Cannot run evals cleanly: {len(val_errors)} validation error(s) found.", file=sys.stderr)
        for err in val_errors:
            print(f"  [ERROR] {err.asset_path} ({err.code}): {err.message}", file=sys.stderr)
        return 1

    results = [run_asset_evals(asset) for asset in assets]
    failed = [r for r in results if not r.passed_gate]

    if args.json:
        print(json.dumps([r.to_dict() for r in results], indent=2))
    else:
        print(f"Executed eval suites for {len(results)} asset(s):")
        for res in results:
            status = "PASS" if res.passed_gate else "FAIL"
            print(
                f"  [{status}] {res.asset_id} v{res.version}: "
                f"{res.passed_cases}/{res.total_cases} ({res.pass_rate:.0%}), "
                f"safety_failures={res.safety_failures}"
            )
            for msg in res.gate_failures:
                print(f"         - {msg}")
            for case in res.case_results:
                if not case.passed:
                    print(f"         - case {case.case_id}: {'; '.join(case.reasons)}")

    return 1 if failed else 0


def cmd_index(args: argparse.Namespace) -> int:
    root = _find_repo_root(args.root)
    assets, issues = validate_repository(root)
    errors = [i for i in issues if i.severity == "error"]
    if errors:
        print(f"Refusing to generate catalog: {len(errors)} validation error(s).", file=sys.stderr)
        return 1

    eval_map = {a.asset_id: run_asset_evals(a) for a in assets}
    catalog = build_catalog_payload(assets, root, eval_results=eval_map)
    if args.check:
        drift = check_catalog_freshness(root, catalog)
        if drift:
            print("Catalog artifacts are out of date:")
            for item in drift:
                print(f"  - {item}")
            return 1
        print("Catalog artifacts are up to date.")
        return 0

    paths = write_catalog_artifacts(root, catalog)
    print("Generated catalog artifacts:")
    for p in paths:
        print(f"  - {p.relative_to(root)}")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    """Run full CI gate: validate + eval suites + catalog freshness."""
    root = _find_repo_root(args.root)
    assets, issues = validate_repository(root)
    errors = [i for i in issues if i.severity == "error"]
    if errors:
        print(f"[FAIL] Validation: {len(errors)} error(s)")
        for issue in errors:
            print(f"  - {issue.asset_path} ({issue.code}): {issue.message}")
        return 1
    print(f"[PASS] Validation: {len(assets)} asset(s)")

    eval_map = {a.asset_id: run_asset_evals(a) for a in assets}
    failed_evals = [r for r in eval_map.values() if not r.passed_gate]
    if failed_evals:
        print(f"[FAIL] Eval gates: {len(failed_evals)} failing asset(s)")
        for r in failed_evals:
            print(f"  - {r.asset_id}: {'; '.join(r.gate_failures)}")
        return 1
    total_cases = sum(r.total_cases for r in eval_map.values())
    passed_cases = sum(r.passed_cases for r in eval_map.values())
    print(f"[PASS] Eval gates: {passed_cases}/{total_cases} case(s) across {len(eval_map)} asset(s)")

    catalog = build_catalog_payload(assets, root, eval_results=eval_map)
    drift = check_catalog_freshness(root, catalog)
    if drift:
        print("[FAIL] Catalog freshness:")
        for item in drift:
            print(f"  - {item}")
        return 1
    print("[PASS] Catalog freshness: catalog.json, CATALOG.md, docs/catalog.html")
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    root = _find_repo_root(args.root)
    assets, _ = validate_repository(root)
    match = next((a for a in assets if a.asset_id == args.asset_id), None)
    if match is None:
        print(f"Asset '{args.asset_id}' not found.", file=sys.stderr)
        return 1
    eval_res = run_asset_evals(match)
    payload = {
        "manifest": match.data,
        "risk_tier": compute_risk_tier(match.data),
        "required_reviewers": required_reviewers_for(match.data),
        "eval_result": eval_res.to_dict(),
    }
    print(json.dumps(payload, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gtm-registry",
        description="Validate, evaluate, and index shared GTM agents and skills.",
    )
    parser.add_argument("--root", help="Repository root directory (defaults to cwd).")
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", help="Validate all manifests and governance policies.")
    p_val.add_argument("--json", action="store_true", help="Output JSON report.")
    p_val.set_defaults(func=cmd_validate)

    p_test = sub.add_parser("test", help="Run deterministic offline eval suites.")
    p_test.add_argument("--json", action="store_true", help="Output JSON report.")
    p_test.set_defaults(func=cmd_test)

    p_idx = sub.add_parser("index", help="Generate catalog.json, CATALOG.md, and docs/catalog.html.")
    p_idx.add_argument("--check", action="store_true", help="Fail if committed catalog files are stale.")
    p_idx.set_defaults(func=cmd_index)

    p_chk = sub.add_parser("check", help="Run validate + test + catalog freshness gate.")
    p_chk.set_defaults(func=cmd_check)

    p_insp = sub.add_parser("inspect", help="Inspect one asset with computed risk and eval summary.")
    p_insp.add_argument("asset_id", help="Asset id to inspect.")
    p_insp.set_defaults(func=cmd_inspect)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
