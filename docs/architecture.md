# Architecture: Shared GTM Agent & Skill Registry

## Goal
Give go-to-market builders one paved road to publish, evaluate, review, and discover agents and skills—without letting unreviewed prompts or unsafe CRM writes slip into production.

## Publish → Validate → Eval → Review → Discover Flow

```mermaid
flowchart LR
    A["Builder PR (agents/ or skills/)"] --> B["Manifest & Policy Validator (validator.py)"]
    B --> C["Offline Eval Suite (evaluator.py)"]
    C --> D["Catalog Freshness Gate (catalog.py)"]
    D --> E["Risk-Tiered Review (CODEOWNERS)"]
    E --> F["Merged Asset + Updated catalog.json / CATALOG.md / catalog.html"]
```

## Key Design Decisions

1. **Zero-dependency core CLI:** `registry/` runs on the Python standard library so CI validation, policy checks, eval execution, and catalog generation stay fast, deterministic, and reproducible everywhere—while `schemas/manifest.schema.json` provides a formal Draft 2020-12 contract validated in CI via `jsonschema`.
2. **Human-in-the-loop by construction:** Aligned with [districtsignal-ai](https://github.com/FrannyBrave/districtsignal-ai) and [retentionsignal-ai](https://github.com/FrannyBrave/retentionsignal-ai), `GOV-01` forbids `direct_write` at the registry boundary. Every mutation-capable asset must declare `pending_approval` and pass `must_require_approval` safety evals.
3. **Negative fixtures as living tests:** `fixtures/invalid/` houses intentionally broken manifests (`direct-crm-write`, `missing-eval-floor`, `duplicate-id`) asserted by the unit test suite so CI rules never silently regress.
4. **Generated catalog with drift protection:** `catalog/catalog.json`, `catalog/CATALOG.md`, and `docs/catalog.html` are deterministically generated from source manifests and eval outputs. `python3 -m registry check` fails if any PR forgets to regenerate them.
5. **Fast rollback metadata:** Every asset carries an explicit `rollback.disable_flag` and `rollback.strategy` so ops teams can halt a misbehaving asset without hunting through code.
