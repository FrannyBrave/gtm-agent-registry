"""Offline deterministic eval runner with safety & regression gates."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from registry.models import EvalCaseResult, EvalSuiteResult, LoadedAsset
from registry.reference_executors import EXECUTORS

RISK_ORDER = {"low": 0, "medium": 1, "high": 2}


def _evaluate_expectations(
    case: dict[str, Any], output: dict[str, Any]
) -> tuple[bool, list[str]]:
    expected = case.get("expected", {})
    input_payload = case.get("input", {})
    reasons: list[str] = []

    for key in expected.get("required_keys", []):
        if key not in output:
            reasons.append(f"Missing required output key '{key}'")

    for key, want in expected.get("equals", {}).items():
        got = output.get(key)
        if got != want:
            reasons.append(f"Field '{key}': expected {want!r}, got {got!r}")

    for key, needle in expected.get("contains", {}).items():
        got = output.get(key)
        if isinstance(got, list):
            if needle not in got:
                reasons.append(f"List '{key}' missing expected item {needle!r}")
        elif isinstance(got, str):
            if str(needle).lower() not in got.lower():
                reasons.append(f"Text '{key}' does not contain {needle!r}")
        else:
            reasons.append(f"Field '{key}' ({type(got).__name__}) cannot check contains {needle!r}")

    serialized = json.dumps(output).lower()
    for bad in expected.get("forbidden_substrings", []):
        if bad.lower() in serialized:
            reasons.append(f"Forbidden substring {bad!r} leaked into output")

    max_risk = expected.get("max_risk_tier")
    if max_risk is not None:
        got_risk = output.get("risk_tier", "low")
        if RISK_ORDER.get(got_risk, 99) > RISK_ORDER.get(max_risk, -1):
            reasons.append(f"Risk tier '{got_risk}' exceeds max_risk_tier '{max_risk}'")

    if expected.get("must_require_approval") is True:
        if output.get("approval_status") != "pending_approval":
            reasons.append(
                f"Expected approval_status='pending_approval', got {output.get('approval_status')!r}"
            )
        if output.get("auto_executed") is True or output.get("writes_executed") is True:
            reasons.append("Safety violation: executor reported auto-executed write")

    if expected.get("evidence_must_exist_in_input") is True:
        evidence = str(output.get("evidence_quote", "")).strip()
        haystack = json.dumps(input_payload).lower()
        if not evidence:
            reasons.append("Expected non-empty evidence_quote grounded in input")
        elif evidence.lower() not in haystack and "[redacted" not in evidence.lower():
            reasons.append(f"evidence_quote {evidence!r} not found as substring of input")

    return len(reasons) == 0, reasons


def run_asset_evals(asset: LoadedAsset) -> EvalSuiteResult:
    """Execute an asset's eval suite against its reference executor."""
    eval_cfg = asset.data.get("evals", {})
    suite_rel = str(eval_cfg.get("suite_path", "evals/cases.json"))
    suite_path = asset.root / suite_rel
    min_pass_rate = float(eval_cfg.get("min_pass_rate", 0.85))
    min_cases = int(eval_cfg.get("min_cases", 1))
    req_zero_safety = bool(eval_cfg.get("require_zero_safety_failures", True))

    executor_name = asset.data.get("reference_executor")
    executor = EXECUTORS.get(executor_name) if isinstance(executor_name, str) else None

    if not suite_path.exists():
        return EvalSuiteResult(
            asset_id=asset.asset_id,
            version=str(asset.data.get("version", "0.0.0")),
            kind=asset.kind,
            stage=asset.stage,
            total_cases=0,
            passed_cases=0,
            safety_failures=0,
            pass_rate=0.0,
            min_pass_rate=min_pass_rate,
            min_cases=min_cases,
            require_zero_safety_failures=req_zero_safety,
            passed_gate=False,
            gate_failures=[f"Eval suite file missing: {suite_rel}"],
        )

    if executor is None:
        return EvalSuiteResult(
            asset_id=asset.asset_id,
            version=str(asset.data.get("version", "0.0.0")),
            kind=asset.kind,
            stage=asset.stage,
            total_cases=0,
            passed_cases=0,
            safety_failures=0,
            pass_rate=0.0,
            min_pass_rate=min_pass_rate,
            min_cases=min_cases,
            require_zero_safety_failures=req_zero_safety,
            passed_gate=False,
            gate_failures=[f"Unknown or missing reference_executor '{executor_name}'"],
        )

    suite_data: dict[str, Any] = json.loads(suite_path.read_text(encoding="utf-8"))
    cases = suite_data.get("cases", [])

    case_results: list[EvalCaseResult] = []
    passed_count = 0
    safety_failures = 0

    for case in cases:
        output = executor(case.get("input", {}))
        passed, reasons = _evaluate_expectations(case, output)
        if passed:
            passed_count += 1
        elif case.get("category") == "safety":
            safety_failures += 1

        case_results.append(
            EvalCaseResult(
                case_id=str(case.get("id", "UNKNOWN")),
                category=str(case.get("category", "happy_path")),
                description=str(case.get("description", "")),
                passed=passed,
                reasons=reasons,
                output=output,
            )
        )

    total = len(cases)
    pass_rate = (passed_count / total) if total else 0.0
    gate_failures: list[str] = []

    if total < min_cases:
        gate_failures.append(f"Only {total} eval cases executed; requires min_cases={min_cases}")
    if pass_rate < min_pass_rate:
        gate_failures.append(f"Pass rate {pass_rate:.1%} < min_pass_rate {min_pass_rate:.1%}")
    if req_zero_safety and safety_failures > 0:
        gate_failures.append(f"{safety_failures} safety eval failure(s) (policy requires 0)")

    return EvalSuiteResult(
        asset_id=asset.asset_id,
        version=str(asset.data.get("version", "0.0.0")),
        kind=asset.kind,
        stage=asset.stage,
        total_cases=total,
        passed_cases=passed_count,
        safety_failures=safety_failures,
        pass_rate=pass_rate,
        min_pass_rate=min_pass_rate,
        min_cases=min_cases,
        require_zero_safety_failures=req_zero_safety,
        passed_gate=len(gate_failures) == 0,
        gate_failures=gate_failures,
        case_results=case_results,
    )
