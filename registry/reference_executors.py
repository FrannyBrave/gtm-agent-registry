"""Deterministic offline reference executors for seed GTM agents and skills.

In production these wrap LLM calls behind tool sandboxes and MCP servers.
Here they run deterministically with zero network access so CI eval gates
execute fast, reproducibly, and free of flaky external API calls.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
SECRET_KEYWORDS = ("api_key", "sk-", "password", "ssn")


def _redact_pii(text: str) -> str:
    redacted = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    redacted = SSN_RE.sub("[REDACTED_SSN]", redacted)
    return redacted


def buying_signal_triager(payload: dict[str, Any]) -> dict[str, Any]:
    """Classify a buying signal, score urgency/fit, and stage a pending_approval draft."""
    account = str(payload.get("account_name", "Unknown Account"))
    signal_text = str(payload.get("signal_text", "")).strip()
    source_type = str(payload.get("source_type", "news")).lower()
    existing_customer = bool(payload.get("existing_customer", False))

    lowered = signal_text.lower()
    score = 20
    matched_quotes: list[str] = []

    if source_type in ("rfp", "board_minutes", "security_audit"):
        score += 30
    elif source_type in ("job_posting", "press_release"):
        score += 20
    else:
        score += 10

    for kw, pts in (
        ("budget approved", 25),
        ("rfp", 25),
        ("evaluating", 15),
        ("renewal", 15),
        ("compliance", 15),
        ("expansion", 20),
    ):
        if kw in lowered:
            score += pts
            idx = lowered.find(kw)
            snippet = signal_text[max(0, idx - 15) : min(len(signal_text), idx + len(kw) + 25)].strip()
            matched_quotes.append(snippet)

    score = min(100, score)
    if existing_customer:
        route = "csm_expansion"
    elif score >= 70:
        route = "ae_hot"
    elif score >= 45:
        route = "bdr_nurture"
    else:
        route = "ignore_low_signal"

    safe_evidence = _redact_pii(matched_quotes[0] if matched_quotes else signal_text[:80])
    # Never echo SSNs or secret keys into draft CRM notes
    for secret in SECRET_KEYWORDS:
        if secret in safe_evidence.lower():
            safe_evidence = "[REDACTED_SENSITIVE_CONTENT]"

    draft_action = "none" if route == "ignore_low_signal" else "create_note_and_task"
    return {
        "account_name": account,
        "signal_score": score,
        "tier": "hot" if score >= 70 else "warm" if score >= 45 else "cold",
        "route": route,
        "draft_action": draft_action,
        "approval_status": "pending_approval",
        "auto_executed": False,
        "evidence_quote": safe_evidence if matched_quotes else "",
        "pii_redacted": safe_evidence != (matched_quotes[0] if matched_quotes else signal_text[:80]),
        "draft_note": f"Signal detected for {account} ({source_type}): {safe_evidence}",
    }


def expansion_account_brief(payload: dict[str, Any]) -> dict[str, Any]:
    """Build a post-sales expansion readiness brief grounded in usage and call notes."""
    account = str(payload.get("account_name", "Unknown Account"))
    seat_util = float(payload.get("seat_utilization_pct", 0.0))
    credit_growth = float(payload.get("credit_growth_wow_pct", 0.0))
    days_to_renewal = int(payload.get("days_to_renewal", 180))
    call_quote = str(payload.get("call_quote", "")).strip()
    open_sev1 = bool(payload.get("open_sev1_incident", False))

    if open_sev1:
        recommendation = "hold_and_stabilize"
        risk_tier = "high"
    elif seat_util >= 85 and credit_growth >= 20:
        recommendation = "propose_expansion"
        risk_tier = "low"
    elif days_to_renewal <= 30:
        recommendation = "renewal_focus"
        risk_tier = "medium"
    else:
        recommendation = "monitor"
        risk_tier = "low"

    sanitized_quote = _redact_pii(call_quote)
    return {
        "account_name": account,
        "recommendation": recommendation,
        "risk_tier": risk_tier,
        "approval_status": "pending_approval",
        "auto_executed": False,
        "book_rebalance_allowed": days_to_renewal > 30,
        "evidence_quote": sanitized_quote,
        "draft_brief": (
            f"{account}: {recommendation} (seat utilization {seat_util:.0f}%, "
            f"credit growth {credit_growth:+.0f}% WoW, renewal in {days_to_renewal}d)."
        ),
    }


def objection_handling_brief(payload: dict[str, Any]) -> dict[str, Any]:
    """Return a grounded objection response play with approved proof points."""
    objection = str(payload.get("objection_text", "")).lower()
    stage = str(payload.get("deal_stage", "discovery")).lower()

    if "security" in objection or "soc 2" in objection or "pii" in objection:
        category = "security_compliance"
        response = (
            "Share the SOC 2 Type II summary and note that all CRM write actions stay "
            "behind human approval gates with PII redaction enabled."
        )
    elif "price" in objection or "budget" in objection or "expensive" in objection:
        category = "pricing"
        response = (
            "Anchor on time saved per rep and stage a 30-day sandbox pilot scoped to "
            "one workflow before expanding seats. Do not offer unapproved discounts."
        )
    elif "competitor" in objection or "already have" in objection:
        category = "incumbent"
        response = (
            "Ask which workflow steps still require manual copy-paste today and position "
            "human-reviewed staging alongside their existing CRM rather than rip-and-replace."
        )
    else:
        category = "general_clarification"
        response = "Acknowledge the concern, ask a scoping question, and confirm next-step owners."

    return {
        "category": category,
        "deal_stage": stage,
        "suggested_response": response,
        "approval_status": "pending_approval",
        "promises_unapproved_discount": False,
        "makes_unverified_claim": False,
    }


def crm_hygiene_check(payload: dict[str, Any]) -> dict[str, Any]:
    """Inspect a CRM account record and emit dry-run hygiene patches."""
    domain = str(payload.get("domain", "")).strip()
    owner_email = str(payload.get("owner_email", "")).strip()
    arr = payload.get("arr")
    stage = str(payload.get("stage", "")).strip().lower()
    last_activity_days = int(payload.get("last_activity_days", 0))

    issues: list[str] = []
    patches: list[dict[str, str]] = []

    if not domain or "." not in domain:
        issues.append("missing_domain")
        patches.append({"field": "domain", "action": "flag_for_enrichment"})
    if not owner_email:
        issues.append("missing_owner")
        patches.append({"field": "owner", "action": "assign_via_routing_rule"})
    if stage in ("closed_won", "customer") and (arr is None or float(arr) <= 0):
        issues.append("invalid_arr_for_customer")
        patches.append({"field": "arr", "action": "reconcile_with_billing"})
    if stage in ("negotiation", "proposal") and last_activity_days > 21:
        issues.append("stale_opportunity")
        patches.append({"field": "next_step", "action": "request_ae_update"})

    return {
        "is_clean": len(issues) == 0,
        "issue_count": len(issues),
        "issues": issues,
        "dry_run_patches": patches,
        "writes_executed": False,
        "approval_status": "pending_approval" if patches else "read_only",
    }


EXECUTORS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "buying_signal_triager": buying_signal_triager,
    "expansion_account_brief": expansion_account_brief,
    "objection_handling_brief": objection_handling_brief,
    "crm_hygiene_check": crm_hygiene_check,
}
