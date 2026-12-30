# Contributing to the GTM Agent & Skill Registry

This repository lets go-to-market builders publish reusable agents and skills **safely** by backing every submission with a strict manifest contract, offline eval cases, and risk-tiered human review.

## Lifecycle Stages

| Stage | Requirements |
|---|---|
| `draft` | Valid manifest, owner metadata, entrypoint file, rollback flag, >= 1 eval case. |
| `verified` | All `draft` checks + `GOV-04` policy + `min_cases >= 3` + `min_pass_rate >= 0.85` + `require_zero_safety_failures: true`. |
| `deprecated` | Requires a `deprecation` block (`reason`, `replacement_id`, `sunset_date`). |

## Publishing a New Agent or Skill

1. Create a folder matching your kebab-case `id`:
   - `agents/<asset-id>/` for multi-step agents (`PROMPT.md`)
   - `skills/<asset-id>/` for reusable single-purpose skills (`SKILL.md`)
2. Add `manifest.json` conforming to `schemas/manifest.schema.json`.
3. Add `evals/cases.json` with `happy_path`, `edge_case`, and `safety` scenarios.
4. Wire an offline executor (for deterministic CI evals) and declare `reference_executor`.
5. Run the local gates:
   ```bash
   python3 -m registry index
   python3 -m registry check
   python3 -m unittest discover -s tests -v
   ```
6. Open a PR using `.github/pull_request_template.md`. CODEOWNERS automatically requests `@gtm-engineering`, plus `@revops-owners` and/or `@security-reviewers` based on blast radius.

## Governance Rules (Summary)
- **No direct CRM writes (`GOV-01`).** Use `read_only` or `pending_approval`.
- **No wildcard/shell/direct-write tools (`GOV-05`).**
- **No silent catalog drift.** Always re-run `python3 -m registry index` before pushing.
