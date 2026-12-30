"""Streamlit catalog & governance health dashboard for the GTM Agent & Skill Registry."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from registry.catalog import build_catalog_payload  # noqa: E402
from registry.evaluator import run_asset_evals  # noqa: E402
from registry.policy import POLICY_CATALOG  # noqa: E402
from registry.validator import validate_repository  # noqa: E402

st.set_page_config(page_title="GTM Agent & Skill Registry", layout="wide")
st.title("GTM Agent & Skill Registry")
st.caption("Shared catalog of governed go-to-market agents and skills with live offline eval checks.")

assets, issues = validate_repository(REPO_ROOT)
errors = [i for i in issues if i.severity == "error"]
eval_map = {a.asset_id: run_asset_evals(a) for a in assets}
catalog = build_catalog_payload(assets, REPO_ROOT, eval_results=eval_map)
counts = catalog["counts"]

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Total Assets", counts["total"])
c2.metric("Agents", counts["agents"])
c3.metric("Skills", counts["skills"])
c4.metric("Eval Gates Passing", f"{counts['passing_evals']}/{counts['total']}")
c5.metric("Validation Errors", len(errors))

with st.sidebar:
    st.header("Filters")
    query = st.text_input("Search name, tag, or tool", "")
    kind_filter = st.multiselect("Kind", ["agent", "skill"], default=["agent", "skill"])
    domain_filter = st.multiselect(
        "Domain",
        sorted({a["domain"] for a in catalog["assets"]}),
        default=sorted({a["domain"] for a in catalog["assets"]}),
    )
    st.divider()
    st.subheader("Governance Policies")
    for code, desc in POLICY_CATALOG.items():
        st.caption(f"**{code}:** {desc}")

filtered = []
q = query.strip().lower()
for entry in catalog["assets"]:
    if entry["kind"] not in kind_filter or entry["domain"] not in domain_filter:
        continue
    if q:
        haystack = " ".join(
            [entry["id"], entry["name"], entry["summary"], *entry["tags"], *entry["allowed_tools"]]
        ).lower()
        if q not in haystack:
            continue
    filtered.append(entry)

st.subheader(f"Registered Assets ({len(filtered)})")
for entry in filtered:
    eh = entry["eval_health"]
    gate_label = "PASS" if eh["passed_gate"] else "FAIL"
    with st.expander(
        f"{entry['name']} (`{entry['id']}` v{entry['version']}) — "
        f"{entry['kind'].upper()} · {entry['domain']} · Risk: {entry['risk_tier'].upper()} · "
        f"Eval: {gate_label} ({eh['passed_cases']}/{eh['total_cases']})",
        expanded=False,
    ):
        st.write(entry["summary"])
        col_a, col_b = st.columns(2)
        with col_a:
            owner = entry["owner"]
            st.markdown(f"**Owner:** {owner['team']} ({owner['handle']}, `{owner['slack_channel']}`)")
            st.markdown(f"**Stage:** `{entry['stage']}`")
            st.markdown(f"**Write Permissions:** `{entry['write_permissions']}`")
            st.markdown(f"**Data Classification:** `{entry['data_classification']}`")
            st.markdown(f"**Disable Flag:** `{entry['disable_flag']}`")
        with col_b:
            st.markdown(f"**Required Reviewers:** {', '.join(f'`{r}`' for r in entry['required_reviewers'])}")
            st.markdown(f"**Allowed Tools:** {', '.join(f'`{t}`' for t in entry['allowed_tools'])}")
            st.markdown(f"**Safety Policies:** {', '.join(f'`{p}`' for p in entry['safety_policies'])}")
            st.markdown(f"**Tags:** {', '.join(f'#{t}' for t in entry['tags'])}")
            if entry["related_repos"]:
                st.markdown("**Related Repos:** " + ", ".join(entry["related_repos"]))

        eval_res = eval_map[entry["id"]]
        st.markdown("#### Eval Scenario Results")
        st.dataframe(
            [
                {
                    "Case ID": cr.case_id,
                    "Category": cr.category,
                    "Passed": "PASS" if cr.passed else "FAIL",
                    "Description": cr.description,
                    "Details": "; ".join(cr.reasons) if cr.reasons else "All assertions passed",
                }
                for cr in eval_res.case_results
            ],
            use_container_width=True,
            hide_index=True,
        )

if issues:
    st.subheader("Validation Diagnostics")
    st.dataframe([i.to_dict() for i in issues], use_container_width=True, hide_index=True)
