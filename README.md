# GTM Agent & Skill Registry

A shared go-to-market repository where builders publish **agents** and **skills** with strict manifest contracts, offline evaluation gates, blast-radius review rules, and an auto-generated catalog—so velocity never compromises revenue-system safety.

> Built as the platform governance companion for my GTM repositories — [districtsignal-ai](https://github.com/FrannyBrave/districtsignal-ai), [retentionsignal-ai](https://github.com/FrannyBrave/retentionsignal-ai), and [wardline-gtm-engineering](https://github.com/FrannyBrave/wardline-gtm-engineering) — applying the evaluation and safety-boundary patterns established in [eduassist.ai](https://github.com/FrannyBrave/eduassist.ai) (versioned rubrics and mandatory-fail gates) and [procure.ai](https://github.com/FrannyBrave/procure.ai) (strict read-only/safety guardrails).

## What It Solves
Most teams struggle when GTM AI shifts from one engineer's prototype to many builders shipping prompts and workflows:
- **Schema drift & missing owners:** Every asset declares a team, Slack escalation channel, semver version, lifecycle stage, and `disable_flag`.
- **Unsafe CRM writes:** `GOV-01` blocks `direct_write` permissions and `GOV-05` blocks wildcard/shell/exec tools in CI—mutations stay `pending_approval`.
- **Silent prompt regressions:** Every `verified` asset ships `evals/cases.json` covering happy paths, edge cases, grounding, and safety rules enforced on every PR (`GOV-04`).
- **Unclear review ownership:** `.github/CODEOWNERS` and `registry/policy.py` tie required reviewers (`@gtm-engineering`, `@revops-owners`, `@security-reviewers`) to blast radius.
- **Hard-to-discover assets:** `python3 -m registry index` generates `catalog/catalog.json`, `catalog/CATALOG.md`, and a standalone searchable `docs/catalog.html` viewer—with CI drift detection.

## Seed Catalog (4 Verified Assets + 3 Negative Fixtures)

| Asset | Kind | Domain | Permissions | Risk | Eval Gate |
|---|---|---|---|---|---|
| [`buying-signal-triager`](agents/buying-signal-triager/README.md) | `agent` | `pre_sales` | `pending_approval` | `medium` | 4/4 (100%) |
| [`expansion-account-brief`](agents/expansion-account-brief/README.md) | `agent` | `post_sales` | `pending_approval` | `medium` | 4/4 (100%) |
| [`objection-handling-brief`](skills/objection-handling-brief/README.md) | `skill` | `enablement` | `read_only` | `low` | 3/3 (100%) |
| [`crm-hygiene-check`](skills/crm-hygiene-check/README.md) | `skill` | `revops` | `read_only` | `medium` | 3/3 (100%) |

Intentionally invalid fixtures under `fixtures/invalid/` prove CI actually catches bad PRs:
- `direct-crm-write` — blocked for `GOV-01` (`direct_write`), `GOV-05` (`hubspot.direct_write`, `shell:rm`), and missing reviewers.
- `missing-eval-floor` — blocked for `GOV-04` (`min_pass_rate < 0.85`, `min_cases < 3`, safety flag disabled).
- `duplicate-id` — blocked for colliding with `buying-signal-triager`.

## Quickstart (Zero External Dependencies)

```bash
# Run full CI gate: validate + eval suites + catalog freshness
python3 -m registry check

# Individual commands
python3 -m registry validate
python3 -m registry test
python3 -m registry index
python3 -m registry inspect buying-signal-triager

# Run unit & negative-fixture tests
python3 -m unittest discover -s tests -v
```

### Browse the Catalog
- **Live catalog (GitHub Pages):** `https://frannybrave.github.io/gtm-agent-registry/` *(enable Settings → Pages → Deploy from `main` / `/docs`)*
- **Zero-install viewer:** open `docs/catalog.html` in any browser.
- **Markdown directory:** read [`catalog/CATALOG.md`](catalog/CATALOG.md).
- **Streamlit dashboard (optional):**
  ```bash
  pip install -r requirements.txt
  streamlit run ui/app.py
  ```

## Repository Layout

```text
schemas/      Formal JSON Schemas (Draft 2020-12) for manifests and eval suites
registry/     Zero-dependency CLI, validator, policy engine, eval runner, catalog builder
agents/       Multi-step GTM agents (PROMPT.md + manifest.json + evals/cases.json)
skills/       Reusable GTM skills (SKILL.md + manifest.json + evals/cases.json)
fixtures/     Intentionally invalid fixtures verifying CI blocks unsafe PRs
catalog/      Auto-generated catalog.json and CATALOG.md
docs/         Architecture notes and standalone docs/catalog.html viewer
ui/           Optional Streamlit governance & health dashboard
tests/        Unit, policy, eval-gate, catalog-drift, and CLI tests
.github/      CODEOWNERS, PR template, and GitHub Actions CI workflow
```

## Further Reading
- [Architecture & Design Decisions](docs/architecture.md)
- [Contributing & Lifecycle Rules](CONTRIBUTING.md)
- [Security & Governance Policy](SECURITY.md)
