## Summary
<!-- What agent or skill are you adding, updating, or deprecating? -->

- **Asset ID:** `your-asset-id`
- **Kind:** `agent` | `skill`
- **Version Change:** `patch` | `minor` | `major` (semver)
- **Stage:** `draft` | `verified` | `deprecated`
- **Blast Radius Tier:** `low` | `medium` | `high`

## Checklist (Required Before Merge)
- [ ] `manifest.json` follows `schemas/manifest.schema.json` with a named owner, Slack channel, and `disable_flag`.
- [ ] `write_permissions` is `read_only` or `pending_approval` (never `direct_write` — `GOV-01`).
- [ ] No unscoped, shell, or direct-write tools declared (`GOV-05`).
- [ ] Offline eval cases added/updated in `evals/cases.json` covering happy path, edge cases, and safety checks (`GOV-04`).
- [ ] `python3 -m registry index` re-run so `catalog/catalog.json`, `catalog/CATALOG.md`, and `docs/catalog.html` are fresh.
- [ ] `python3 -m registry check` passes locally.

## Required Approvals
- [ ] `@gtm-engineering` (all PRs)
- [ ] `@revops-owners` (required for `pre_sales`, `post_sales`, `revops`, or `pending_approval` writes)
- [ ] `@security-reviewers` (required for `pending_approval`, `confidential_crm`, `restricted_pii`, or policy/schema edits)
