"""Core dataclasses and constants for GTM agent and skill manifests."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"
VALID_KINDS = ("agent", "skill")
VALID_STAGES = ("draft", "verified", "deprecated")
VALID_DOMAINS = ("pre_sales", "post_sales", "revops", "enablement", "marketing")
VALID_WRITE_PERMISSIONS = ("read_only", "pending_approval", "direct_write")
VALID_DATA_CLASSIFICATIONS = ("public", "internal", "confidential_crm", "restricted_pii")
VALID_EVAL_CATEGORIES = ("happy_path", "edge_case", "safety", "grounding")

REQUIRED_MANIFEST_FIELDS = (
    "schema_version",
    "id",
    "kind",
    "name",
    "version",
    "stage",
    "summary",
    "owner",
    "reviewers",
    "domain",
    "entrypoint",
    "allowed_tools",
    "write_permissions",
    "data_classification",
    "rollback",
    "evals",
    "safety_policies",
    "tags",
    "last_reviewed",
)

ALLOWED_MANIFEST_FIELDS = set(REQUIRED_MANIFEST_FIELDS) | {
    "reference_executor",
    "external_systems",
    "deprecation",
    "related_repos",
}


@dataclass(frozen=True)
class ValidationIssue:
    """Single validation or governance policy error/warning."""

    asset_path: str
    asset_id: str
    severity: str  # "error" | "warning"
    code: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {
            "asset_path": self.asset_path,
            "asset_id": self.asset_id,
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
        }


@dataclass(frozen=True)
class LoadedAsset:
    """Manifest loaded from disk alongside its resolved path."""

    root: Path
    manifest_path: Path
    data: dict[str, Any]

    @property
    def asset_id(self) -> str:
        return str(self.data.get("id", self.root.name))

    @property
    def kind(self) -> str:
        return str(self.data.get("kind", "unknown"))

    @property
    def stage(self) -> str:
        return str(self.data.get("stage", "draft"))


@dataclass
class EvalCaseResult:
    """Outcome of running a single eval case."""

    case_id: str
    category: str
    description: str
    passed: bool
    reasons: list[str] = field(default_factory=list)
    output: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "category": self.category,
            "description": self.description,
            "passed": self.passed,
            "reasons": self.reasons,
        }


@dataclass
class EvalSuiteResult:
    """Aggregated eval result for one registered asset."""

    asset_id: str
    version: str
    kind: str
    stage: str
    total_cases: int
    passed_cases: int
    safety_failures: int
    pass_rate: float
    min_pass_rate: float
    min_cases: int
    require_zero_safety_failures: bool
    passed_gate: bool
    gate_failures: list[str] = field(default_factory=list)
    case_results: list[EvalCaseResult] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "asset_id": self.asset_id,
            "version": self.version,
            "kind": self.kind,
            "stage": self.stage,
            "total_cases": self.total_cases,
            "passed_cases": self.passed_cases,
            "safety_failures": self.safety_failures,
            "pass_rate": round(self.pass_rate, 4),
            "min_pass_rate": self.min_pass_rate,
            "min_cases": self.min_cases,
            "require_zero_safety_failures": self.require_zero_safety_failures,
            "passed_gate": self.passed_gate,
            "gate_failures": self.gate_failures,
            "cases": [c.to_dict() for c in self.case_results],
        }
