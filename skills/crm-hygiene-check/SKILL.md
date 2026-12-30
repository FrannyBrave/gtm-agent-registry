# CRM Hygiene Check — Skill Specification

## Purpose
Emit idempotent, dry-run field patches for dirty CRM account records without mutating production CRM objects.

## Checks
1. `missing_domain`: domain blank or missing TLD.
2. `missing_owner`: account owner email missing.
3. `invalid_arr_for_customer`: `closed_won` / `customer` record with null or non-positive ARR.
4. `stale_opportunity`: `proposal` / `negotiation` deal untouched for >21 days.

## Guardrail
`writes_executed` must always remain `false`; any proposed patches surface as `pending_approval`.
