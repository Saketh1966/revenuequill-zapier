"""Streamlit RevOps dashboard for RevenueQuill billing leakage & draft notices."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from revenuequill.config import get_settings
from revenuequill.reconciliation import generate_synthetic_billing_ledger
from revenuequill.store import RevenueQuillStore
from revenuequill.zapier_runner import (
    execute_zapier_reconciliation_locally,
    validate_zapier_specs,
)

st.set_page_config(page_title="RevenueQuill | RevOps & Zapier", layout="wide")
st.title("RevenueQuill — SaaS Billing Leakage & Zapier Draft Recovery Console")

store = RevenueQuillStore(get_settings().db_path)

with st.sidebar:
    if st.button("Seed 80 Synthetic Billing Subscriptions"):
        recs, _ = generate_synthetic_billing_ledger(seed=42, count=80)
        store.reset()
        store.upsert_subscriptions(recs)
        st.success(f"Seeded {len(recs)} billing accounts.")

    v = validate_zapier_specs("automation/zapier")
    st.subheader("Zapier App & Zap Specs")
    st.write(f"`{v.app_title}` | Draft-Only: {v.draft_only_enforced}")

subs = store.list_subscriptions()
if not subs:
    st.info("Click 'Seed 80 Synthetic Billing Subscriptions' in the sidebar to begin.")
else:
    if st.button("Execute Zapier Reconciliation Flow (Draft Mode)"):
        res = execute_zapier_reconciliation_locally(store, run_id="UI-ZAP-01")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Accounts Audited", res.accounts_audited)
        c2.metric("Leakage Accounts", res.leakage_accounts_found)
        c3.metric("Recoverable Revenue", f"${res.total_recoverable_usd:,.2f}")
        c4.metric("Draft Notices Queued", res.draft_notices_queued)
        st.dataframe(pd.DataFrame([f.model_dump() for f in res.findings if f.recoverable_usd > 0]))

    st.subheader("Hash-Chained Audit Trail")
    st.dataframe(pd.DataFrame(store.list_audit_events(limit=25)))
