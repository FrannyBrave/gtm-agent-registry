# Security & Governance Policy

This registry enforces defense-in-depth controls before any GTM agent or skill reaches sellers or revenue systems.

## Policy Catalog

| ID | Rule | Enforcement |
|---|---|---|
| `GOV-01` | External revenue mutations must stage as `pending_approval`; `direct_write` is prohibited. | Automated (`validator.py`) + eval check (`must_require_approval`) |
| `GOV-02` | Customer PII/secrets (emails, SSNs, API keys) must be redacted from drafted outputs. | Automated safety evals (`forbidden_substrings`) |
| `GOV-03` | Buyer-facing and signal claims must stay grounded in source input. | Automated grounding evals (`evidence_must_exist_in_input`) |
| `GOV-04` | Verified assets require >= 3 offline eval cases, >= 85% pass rate, and 0 safety failures. | Automated (`validator.py` + `evaluator.py` + CI) |
| `GOV-05` | Forbidden tools (`*`, `shell:*`, `bash:*`, `exec:*`, `*.direct_write`, `email.send_immediately`) are blocked. | Automated (`policy.py` + `validator.py`) |
| `GOV-06` | Named team owner, Slack channel, rollback strategy, and `UPPER_SNAKE_CASE` disable flag required. | Automated (`validator.py`) |

## Blast-Radius Review Matrix

| Tier | Trigger | Required Reviewers |
|---|---|---|
| `low` | `read_only` + `public` / `internal` data | `@gtm-engineering` (+ `@enablement-owners` for enablement skills) |
| `medium` | `pending_approval` OR `confidential_crm` data | `@gtm-engineering` + `@revops-owners` + `@security-reviewers` |
| `high` | `restricted_pii` OR prohibited `direct_write` | Blocked if `direct_write`; otherwise requires `@gtm-engineering` + `@revops-owners` + `@security-reviewers` |

## Reporting a Policy Bypass or Vulnerable Prompt
Open a private security report or ping `#gtm-agents` / `#security-reviewers` with the asset `id`, version, and `disable_flag` so the asset can be disabled immediately.
