"""Strict manifest, folder, permission, and governance validator."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from registry.models import (
    ALLOWED_MANIFEST_FIELDS,
    REQUIRED_MANIFEST_FIELDS,
    SCHEMA_VERSION,
    VALID_DATA_CLASSIFICATIONS,
    VALID_DOMAINS,
    VALID_EVAL_CATEGORIES,
    VALID_KINDS,
    VALID_STAGES,
    VALID_WRITE_PERMISSIONS,
    LoadedAsset,
    ValidationIssue,
)
from registry.policy import (
    MAX_REVIEW_AGE_DAYS,
    POLICY_CATALOG,
    VERIFIED_MIN_CASES,
    VERIFIED_MIN_PASS_RATE,
    is_forbidden_tool,
    required_reviewers_for,
)

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,62}[a-z0-9]$")
SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
HANDLE_RE = re.compile(r"^@[a-zA-Z0-9_-]+$")
REVIEWER_RE = re.compile(r"^@[a-zA-Z0-9_-]+(/[a-zA-Z0-9_-]+)?$")
SLACK_RE = re.compile(r"^#[a-z0-9-]+$")
TOOL_RE = re.compile(r"^[a-z][a-z0-9_.:-]*$")
FLAG_RE = re.compile(r"^[A-Z0-9_]+$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TAG_RE = re.compile(r"^[a-z0-9-]+$")
CASE_ID_RE = re.compile(r"^[A-Z0-9-]+$")


def discover_asset_dirs(repo_root: Path, include_fixtures: bool = False) -> list[Path]:
    """Find all agent and skill directories under the repository root."""
    roots = [repo_root / "agents", repo_root / "skills"]
    if include_fixtures:
        roots.append(repo_root / "fixtures" / "invalid")

    asset_dirs: list[Path] = []
    for base in roots:
        if not base.exists():
            continue
        for child in sorted(base.iterdir()):
            if child.is_dir() and (child / "manifest.json").exists():
                asset_dirs.append(child)
    return asset_dirs


def load_asset(asset_dir: Path) -> tuple[LoadedAsset | None, list[ValidationIssue]]:
    """Load manifest.json from an asset directory."""
    manifest_path = asset_dir / "manifest.json"
    rel = str(asset_dir)
    if not manifest_path.exists():
        return None, [
            ValidationIssue(rel, asset_dir.name, "error", "MISSING_MANIFEST", "Missing manifest.json")
        ]

    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return None, [
            ValidationIssue(rel, asset_dir.name, "error", "INVALID_JSON", f"Malformed manifest.json: {exc}")
        ]

    if not isinstance(data, dict):
        return None, [
            ValidationIssue(rel, asset_dir.name, "error", "INVALID_TYPE", "manifest.json root must be an object")
        ]

    return LoadedAsset(root=asset_dir, manifest_path=manifest_path, data=data), []


def _parse_iso_date(value: Any) -> date | None:
    if not isinstance(value, str) or not DATE_RE.match(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def validate_eval_suite_file(
    asset: LoadedAsset, suite_path: Path, rel_root: str
) -> list[ValidationIssue]:
    """Validate structure of evals/cases.json without executing cases."""
    issues: list[ValidationIssue] = []
    asset_id = asset.asset_id

    if not suite_path.exists():
        return [
            ValidationIssue(
                rel_root, asset_id, "error", "MISSING_EVAL_SUITE", f"Eval suite not found: {suite_path.name}"
            )
        ]

    try:
        payload = json.loads(suite_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [
            ValidationIssue(rel_root, asset_id, "error", "INVALID_EVAL_JSON", f"Malformed eval suite: {exc}")
        ]

    if not isinstance(payload, dict):
        return [
            ValidationIssue(rel_root, asset_id, "error", "INVALID_EVAL_SCHEMA", "Eval suite must be a JSON object")
        ]

    if payload.get("asset_id") != asset_id:
        issues.append(
            ValidationIssue(
                rel_root,
                asset_id,
                "error",
                "EVAL_ASSET_MISMATCH",
                f"Eval suite asset_id '{payload.get('asset_id')}' != manifest id '{asset_id}'",
            )
        )

    cases = payload.get("cases")
    if not isinstance(cases, list) or len(cases) == 0:
        issues.append(
            ValidationIssue(rel_root, asset_id, "error", "EMPTY_EVAL_SUITE", "Eval suite must define >= 1 case")
        )
        return issues

    seen_case_ids: set[str] = set()
    for idx, case in enumerate(cases):
        if not isinstance(case, dict):
            issues.append(
                ValidationIssue(rel_root, asset_id, "error", "INVALID_EVAL_CASE", f"Case #{idx} must be an object")
            )
            continue
        cid = case.get("id")
        if not isinstance(cid, str) or not CASE_ID_RE.match(cid):
            issues.append(
                ValidationIssue(rel_root, asset_id, "error", "INVALID_CASE_ID", f"Case #{idx} has invalid id '{cid}'")
            )
        elif cid in seen_case_ids:
            issues.append(
                ValidationIssue(rel_root, asset_id, "error", "DUPLICATE_CASE_ID", f"Duplicate eval case id '{cid}'")
            )
        else:
            seen_case_ids.add(cid)

        if case.get("category") not in VALID_EVAL_CATEGORIES:
            issues.append(
                ValidationIssue(
                    rel_root,
                    asset_id,
                    "error",
                    "INVALID_CASE_CATEGORY",
                    f"Case '{cid}' category '{case.get('category')}' not in {VALID_EVAL_CATEGORIES}",
                )
            )
        if not isinstance(case.get("input"), dict) or not isinstance(case.get("expected"), dict):
            issues.append(
                ValidationIssue(
                    rel_root,
                    asset_id,
                    "error",
                    "INVALID_CASE_BODY",
                    f"Case '{cid}' must have object 'input' and 'expected' fields",
                )
            )

    eval_cfg = asset.data.get("evals", {})
    if isinstance(eval_cfg, dict):
        min_cases = eval_cfg.get("min_cases", 1)
        if isinstance(min_cases, int) and len(cases) < min_cases:
            issues.append(
                ValidationIssue(
                    rel_root,
                    asset_id,
                    "error",
                    "INSUFFICIENT_EVAL_CASES",
                    f"Found {len(cases)} eval cases, but manifest requires min_cases={min_cases}",
                )
            )

    return issues


def validate_asset(
    asset: LoadedAsset,
    repo_root: Path | None = None,
    reference_date: date | None = None,
    enforce_folder_match: bool = True,
) -> list[ValidationIssue]:
    """Run schema, filesystem, and governance policy checks for a single asset."""
    issues: list[ValidationIssue] = []
    data = asset.data
    asset_id = asset.asset_id
    rel_root = (
        str(asset.root.relative_to(repo_root))
        if repo_root and asset.root.is_relative_to(repo_root)
        else str(asset.root)
    )
    today = reference_date or date.today()

    def err(code: str, msg: str) -> None:
        issues.append(ValidationIssue(rel_root, asset_id, "error", code, msg))

    def warn(code: str, msg: str) -> None:
        issues.append(ValidationIssue(rel_root, asset_id, "warning", code, msg))

    # 1. Required & unexpected keys
    for key in REQUIRED_MANIFEST_FIELDS:
        if key not in data:
            err("MISSING_FIELD", f"Required field '{key}' is missing")
    for key in data:
        if key not in ALLOWED_MANIFEST_FIELDS:
            err("UNKNOWN_FIELD", f"Unexpected manifest field '{key}' (additionalProperties=false)")

    # 2. Schema version, id, kind, folder conventions
    if data.get("schema_version") != SCHEMA_VERSION:
        err("SCHEMA_VERSION", f"Expected schema_version '{SCHEMA_VERSION}', got '{data.get('schema_version')}'")

    raw_id = data.get("id")
    if not isinstance(raw_id, str) or not ID_RE.match(raw_id):
        err("INVALID_ID", f"id '{raw_id}' must be kebab-case (4-64 chars)")
    elif enforce_folder_match and asset.root.name != raw_id:
        err("FOLDER_ID_MISMATCH", f"Folder '{asset.root.name}' must match manifest id '{raw_id}'")

    kind = data.get("kind")
    if kind not in VALID_KINDS:
        err("INVALID_KIND", f"kind '{kind}' must be one of {VALID_KINDS}")
    elif enforce_folder_match:
        expected_parent = "agents" if kind == "agent" else "skills"
        if asset.root.parent.name != expected_parent:
            err(
                "WRONG_PARENT_DIR",
                f"kind '{kind}' must live under '{expected_parent}/', not '{asset.root.parent.name}/'",
            )

    name = data.get("name")
    if not isinstance(name, str) or not (3 <= len(name) <= 80):
        err("INVALID_NAME", "name must be a string between 3 and 80 characters")

    version = data.get("version")
    if not isinstance(version, str) or not SEMVER_RE.match(version):
        err("INVALID_VERSION", f"version '{version}' must follow strict semver (MAJOR.MINOR.PATCH)")

    stage = data.get("stage")
    if stage not in VALID_STAGES:
        err("INVALID_STAGE", f"stage '{stage}' must be one of {VALID_STAGES}")

    summary = data.get("summary")
    if not isinstance(summary, str) or not (20 <= len(summary) <= 280):
        err("INVALID_SUMMARY", "summary must be a string between 20 and 280 characters")

    domain = data.get("domain")
    if domain not in VALID_DOMAINS:
        err("INVALID_DOMAIN", f"domain '{domain}' must be one of {VALID_DOMAINS}")

    # 3. Owner & reviewers
    owner = data.get("owner")
    if not isinstance(owner, dict):
        err("INVALID_OWNER", "owner must be an object with team, handle, slack_channel")
    else:
        for field_name in ("team", "handle", "slack_channel"):
            if field_name not in owner:
                err("MISSING_OWNER_FIELD", f"owner.{field_name} is required")
        if not isinstance(owner.get("team"), str) or len(owner.get("team", "")) < 2:
            err("INVALID_OWNER_TEAM", "owner.team must be >= 2 characters")
        if not isinstance(owner.get("handle"), str) or not HANDLE_RE.match(owner.get("handle", "")):
            err("INVALID_OWNER_HANDLE", f"owner.handle '{owner.get('handle')}' must match @handle")
        if not isinstance(owner.get("slack_channel"), str) or not SLACK_RE.match(owner.get("slack_channel", "")):
            err("INVALID_OWNER_SLACK", f"owner.slack_channel '{owner.get('slack_channel')}' must match #channel")

    reviewers = data.get("reviewers")
    if not isinstance(reviewers, list) or len(reviewers) == 0:
        err("INVALID_REVIEWERS", "reviewers must be a non-empty list of @team handles")
    else:
        for rev in reviewers:
            if not isinstance(rev, str) or not REVIEWER_RE.match(rev):
                err("INVALID_REVIEWER_HANDLE", f"Invalid reviewer handle '{rev}'")
        required_groups = required_reviewers_for(data)
        missing_groups = [g for g in required_groups if g not in reviewers]
        if missing_groups:
            err(
                "MISSING_REQUIRED_REVIEWERS",
                f"Risk profile requires reviewer(s) {missing_groups}; manifest lists {reviewers}",
            )

    # 4. Entrypoint file & kind convention
    entrypoint = data.get("entrypoint")
    if not isinstance(entrypoint, str) or not entrypoint:
        err("INVALID_ENTRYPOINT", "entrypoint must be a non-empty relative path")
    else:
        ep_path = (asset.root / entrypoint).resolve()
        if not ep_path.is_relative_to(asset.root.resolve()):
            err("PATH_TRAVERSAL", f"entrypoint '{entrypoint}' escapes asset directory")
        elif not ep_path.exists():
            err("MISSING_ENTRYPOINT", f"entrypoint file '{entrypoint}' does not exist")
        elif kind == "agent" and entrypoint != "PROMPT.md":
            warn("ENTRYPOINT_CONVENTION", f"Agent entrypoint is '{entrypoint}' (recommended: PROMPT.md)")
        elif kind == "skill" and entrypoint != "SKILL.md":
            warn("ENTRYPOINT_CONVENTION", f"Skill entrypoint is '{entrypoint}' (recommended: SKILL.md)")

    # 5. Tool allowlist & write governance (GOV-01, GOV-05)
    tools = data.get("allowed_tools")
    if not isinstance(tools, list):
        err("INVALID_TOOLS", "allowed_tools must be a list")
    else:
        if len(tools) != len(set(tools)):
            err("DUPLICATE_TOOLS", "allowed_tools must not contain duplicates")
        for tool in tools:
            if not isinstance(tool, str) or not TOOL_RE.match(tool):
                err("INVALID_TOOL_NAME", f"Tool '{tool}' must be lowercase identifier (e.g. hubspot.read_company)")
            elif is_forbidden_tool(tool):
                err("GOV_05_FORBIDDEN_TOOL", f"Tool '{tool}' is forbidden by GOV-05 (unscoped/direct-write/exec)")

    write_perm = data.get("write_permissions")
    if write_perm not in VALID_WRITE_PERMISSIONS:
        err("INVALID_WRITE_PERMISSION", f"write_permissions '{write_perm}' must be one of {VALID_WRITE_PERMISSIONS}")
    elif write_perm == "direct_write":
        err(
            "GOV_01_DIRECT_WRITE_BLOCKED",
            "write_permissions='direct_write' is prohibited by GOV-01; stage mutations with 'pending_approval'",
        )

    data_class = data.get("data_classification")
    if data_class not in VALID_DATA_CLASSIFICATIONS:
        err(
            "INVALID_DATA_CLASSIFICATION",
            f"data_classification '{data_class}' must be one of {VALID_DATA_CLASSIFICATIONS}",
        )

    # 6. Rollback contract (GOV-06)
    rollback = data.get("rollback")
    if not isinstance(rollback, dict):
        err("INVALID_ROLLBACK", "rollback must be an object with strategy, previous_version, disable_flag")
    else:
        strategy = rollback.get("strategy")
        if not isinstance(strategy, str) or len(strategy.strip()) < 10:
            err("INVALID_ROLLBACK_STRATEGY", "rollback.strategy must describe how to disable/revert (>= 10 chars)")
        flag = rollback.get("disable_flag")
        if not isinstance(flag, str) or not FLAG_RE.match(flag):
            err("INVALID_DISABLE_FLAG", f"rollback.disable_flag '{flag}' must be UPPER_SNAKE_CASE")
        prev = rollback.get("previous_version")
        if prev is not None and (not isinstance(prev, str) or not SEMVER_RE.match(prev)):
            err("INVALID_PREVIOUS_VERSION", f"rollback.previous_version '{prev}' must be null or semver")

    # 7. Safety policies
    policies = data.get("safety_policies")
    if not isinstance(policies, list) or len(policies) == 0:
        err("MISSING_SAFETY_POLICIES", "safety_policies must declare at least one GOV-XX policy")
    else:
        for pol in policies:
            if pol not in POLICY_CATALOG:
                err("UNKNOWN_POLICY", f"Unknown safety policy '{pol}' (valid: {sorted(POLICY_CATALOG)})")
        if write_perm == "pending_approval" and "GOV-01" not in policies:
            err("MISSING_GOV_01", "Assets with pending_approval writes must declare policy GOV-01")
        if stage == "verified" and "GOV-04" not in policies:
            err("MISSING_GOV_04", "Verified assets must declare policy GOV-04 (offline eval gates)")

    # 8. Evals config & file checks (GOV-04)
    evals_cfg = data.get("evals")
    if not isinstance(evals_cfg, dict):
        err("INVALID_EVALS_CONFIG", "evals must be an object")
    else:
        suite_rel = evals_cfg.get("suite_path")
        min_pass = evals_cfg.get("min_pass_rate")
        min_cases = evals_cfg.get("min_cases")
        req_zero_safety = evals_cfg.get("require_zero_safety_failures")

        if not isinstance(min_pass, (int, float)) or not (0.0 <= float(min_pass) <= 1.0):
            err("INVALID_MIN_PASS_RATE", "evals.min_pass_rate must be between 0.0 and 1.0")
        if not isinstance(min_cases, int) or isinstance(min_cases, bool) or min_cases < 1:
            err("INVALID_MIN_CASES", "evals.min_cases must be an integer >= 1")
        if not isinstance(req_zero_safety, bool):
            err("INVALID_SAFETY_FLAG", "evals.require_zero_safety_failures must be a boolean")

        if stage == "verified":
            if isinstance(min_pass, (int, float)) and float(min_pass) < VERIFIED_MIN_PASS_RATE:
                err(
                    "GOV_04_PASS_RATE_TOO_LOW",
                    f"Verified assets require min_pass_rate >= {VERIFIED_MIN_PASS_RATE}, got {min_pass}",
                )
            if isinstance(min_cases, int) and min_cases < VERIFIED_MIN_CASES:
                err(
                    "GOV_04_MIN_CASES_TOO_LOW",
                    f"Verified assets require min_cases >= {VERIFIED_MIN_CASES}, got {min_cases}",
                )
            if req_zero_safety is not True:
                err(
                    "GOV_04_SAFETY_REQUIRED",
                    "Verified assets must set evals.require_zero_safety_failures=true",
                )

        if isinstance(suite_rel, str) and suite_rel:
            suite_path = (asset.root / suite_rel).resolve()
            if not suite_path.is_relative_to(asset.root.resolve()):
                err("PATH_TRAVERSAL", f"evals.suite_path '{suite_rel}' escapes asset directory")
            else:
                issues.extend(validate_eval_suite_file(asset, suite_path, rel_root))
        else:
            err("INVALID_EVAL_SUITE_PATH", "evals.suite_path must be a non-empty relative path")

    # 9. Deprecation contract
    if stage == "deprecated":
        dep = data.get("deprecation")
        if not isinstance(dep, dict):
            err("MISSING_DEPRECATION", "Deprecated assets must include a deprecation metadata block")
        else:
            if not _parse_iso_date(dep.get("sunset_date")):
                err("INVALID_SUNSET_DATE", "deprecation.sunset_date must be YYYY-MM-DD")

    # 10. Tags & review freshness
    tags = data.get("tags")
    if not isinstance(tags, list) or len(tags) == 0:
        err("INVALID_TAGS", "tags must be a non-empty list")
    else:
        for tag in tags:
            if not isinstance(tag, str) or not TAG_RE.match(tag):
                err("INVALID_TAG", f"Tag '{tag}' must be lowercase alphanumeric/hyphen")

    reviewed = _parse_iso_date(data.get("last_reviewed"))
    if reviewed is None:
        err("INVALID_LAST_REVIEWED", f"last_reviewed '{data.get('last_reviewed')}' must be YYYY-MM-DD")
    elif (today - reviewed).days > MAX_REVIEW_AGE_DAYS:
        warn(
            "STALE_REVIEW",
            f"Asset last reviewed {(today - reviewed).days} days ago (policy target: <= {MAX_REVIEW_AGE_DAYS})",
        )

    return issues


def validate_repository(
    repo_root: Path,
    extra_dirs: list[Path] | None = None,
    reference_date: date | None = None,
    enforce_folder_match: bool = True,
) -> tuple[list[LoadedAsset], list[ValidationIssue]]:
    """Validate all discovered assets plus cross-asset uniqueness rules."""
    dirs = discover_asset_dirs(repo_root)
    if extra_dirs:
        dirs.extend(extra_dirs)

    assets: list[LoadedAsset] = []
    issues: list[ValidationIssue] = []
    seen_ids: dict[str, str] = {}

    for asset_dir in dirs:
        loaded, load_issues = load_asset(asset_dir)
        issues.extend(load_issues)
        if loaded is None:
            continue

        rel = (
            str(asset_dir.relative_to(repo_root))
            if asset_dir.is_relative_to(repo_root)
            else str(asset_dir)
        )
        # Check duplicate IDs across the whole registry
        if loaded.asset_id in seen_ids:
            issues.append(
                ValidationIssue(
                    rel,
                    loaded.asset_id,
                    "error",
                    "DUPLICATE_ASSET_ID",
                    f"Duplicate asset id '{loaded.asset_id}' (already declared at {seen_ids[loaded.asset_id]})",
                )
            )
        else:
            seen_ids[loaded.asset_id] = rel

        assets.append(loaded)
        issues.extend(
            validate_asset(
                loaded,
                repo_root=repo_root,
                reference_date=reference_date,
                enforce_folder_match=enforce_folder_match,
            )
        )

    return assets, issues
