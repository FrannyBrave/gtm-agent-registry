"""Governance policies, blast-radius tiers, and required reviewer rules."""

from __future__ import annotations

from typing import Any

# Policy catalog referenced by manifest `safety_policies`
POLICY_CATALOG: dict[str, str] = {
    "GOV-01": "Human approval required before any mutation to an external revenue system (pending_approval only).",
    "GOV-02": "No PII/restricted customer secrets echoed into external drafts or logs.",
    "GOV-03": "All signal, risk, and buyer-facing claims must be grounded in source evidence.",
    "GOV-04": "Every verified asset must maintain offline eval cases meeting its pass-rate floor.",
    "GOV-05": "Forbidden direct-write, shell, or wildcard tool permissions are blocked at CI time.",
    "GOV-06": "Every asset requires a named team owner, Slack escalation channel, and disable flag.",
}

# Tool patterns that builders may never declare in a shared GTM asset manifest
FORBIDDEN_TOOL_PATTERNS = (
    "*",
    "shell",
    "bash",
    "exec",
    "crm.direct_write",
    "hubspot.direct_write",
    "salesforce.direct_write",
    "email.send_immediately",
)

# Minimum review teams required based on asset blast radius
BASE_REVIEWERS = ("@gtm-engineering",)
REVOPS_REVIEWERS = ("@revops-owners",)
SECURITY_REVIEWERS = ("@security-reviewers",)

VERIFIED_MIN_PASS_RATE = 0.85
VERIFIED_MIN_CASES = 3
MAX_REVIEW_AGE_DAYS = 180


def is_forbidden_tool(tool_name: str) -> bool:
    """Return True if a tool identifier violates GOV-05."""
    lowered = tool_name.strip().lower()
    if lowered in FORBIDDEN_TOOL_PATTERNS:
        return True
    if lowered.endswith(".*") or lowered.endswith(".direct_write"):
        return True
    return lowered.startswith(("shell:", "bash:", "exec:"))


def compute_risk_tier(manifest: dict[str, Any]) -> str:
    """Classify asset blast radius as low, medium, or high."""
    write_perm = manifest.get("write_permissions", "read_only")
    data_class = manifest.get("data_classification", "public")

    if write_perm == "direct_write" or data_class == "restricted_pii":
        return "high"
    if write_perm == "pending_approval" or data_class == "confidential_crm":
        return "medium"
    return "low"


def required_reviewers_for(manifest: dict[str, Any]) -> list[str]:
    """Compute required reviewer groups based on permission & data tiers."""
    required = list(BASE_REVIEWERS)
    write_perm = manifest.get("write_permissions")
    data_class = manifest.get("data_classification")
    domain = manifest.get("domain")

    if write_perm == "pending_approval" or domain in ("pre_sales", "post_sales", "revops"):
        for group in REVOPS_REVIEWERS:
            if group not in required:
                required.append(group)

    if write_perm in ("pending_approval", "direct_write") or data_class in (
        "confidential_crm",
        "restricted_pii",
    ):
        for group in SECURITY_REVIEWERS:
            if group not in required:
                required.append(group)

    return required
