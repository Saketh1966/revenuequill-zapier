"""Zapier App Definition & Zap JSON validator + local draft-only RevOps runner."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from revenuequill.models import LeakageFinding, ZapierReconciliationSummary
from revenuequill.reconciliation import reconcile_subscription_billing
from revenuequill.store import RevenueQuillStore


class ZapierSpecValidation(BaseModel):
    """Validation summary for Zapier Platform CLI app schema & exported Zap workflow JSON."""

    app_title: str
    triggers_count: int
    creates_count: int
    zap_steps_count: int
    draft_only_enforced: bool
    is_valid_zapier_spec: bool


def validate_zapier_specs(zapier_dir: str | Path) -> ZapierSpecValidation:
    """Validate Zapier CLI app definition JSON and Zap workflow steps."""
    base = Path(zapier_dir)
    app_def: dict[str, Any] = json.loads(
        (base / "zapier_app_definition.json").read_text(encoding="utf-8")
    )
    zap_def: dict[str, Any] = json.loads(
        (base / "zaps" / "revenue_leakage_recovery.zap.json").read_text(encoding="utf-8")
    )
    steps = zap_def.get("steps", [])
    draft_ok = any(bool(s.get("draft_only")) for s in steps if isinstance(s, dict))
    valid = (
        bool(app_def.get("title"))
        and len(app_def.get("triggers", {})) >= 1
        and len(app_def.get("creates", {})) >= 1
        and len(steps) >= 3
        and draft_ok
    )
    return ZapierSpecValidation(
        app_title=str(app_def.get("title", "unnamed")),
        triggers_count=len(app_def.get("triggers", {})),
        creates_count=len(app_def.get("creates", {})),
        zap_steps_count=len(steps),
        draft_only_enforced=draft_ok,
        is_valid_zapier_spec=valid,
    )


def execute_zapier_reconciliation_locally(
    store: RevenueQuillStore, run_id: str = "LOCAL-ZAP-01"
) -> ZapierReconciliationSummary:
    """Execute metered billing reconciliation and queue draft-only dunning locally."""
    subs = store.list_subscriptions()
    findings: list[LeakageFinding] = []
    dups = 0

    for sub in subs:
        run_key = f"{run_id}:{sub.account_id}"
        cached = store.get_finding(run_key)
        if cached is not None:
            dups += 1
            findings.append(cached)
            continue

        finding = reconcile_subscription_billing(sub)
        store.save_finding(run_key, finding)
        if finding.recoverable_usd > 0:
            store.append_audit_event(
                ref_id=sub.account_id,
                event_type="ZAP_DRAFT_DUNNING_QUEUED",
                actor="zapier-draft-action",
                payload={
                    "recoverable_usd": finding.recoverable_usd,
                    "reasons": finding.leakage_reasons,
                },
            )
        findings.append(finding)

    leaking = [f for f in findings if f.recoverable_usd > 0]
    drafts = [f for f in findings if f.communication_mode == "DRAFT_ONLY_QUEUED"]
    return ZapierReconciliationSummary(
        run_id=run_id,
        accounts_audited=len(findings),
        leakage_accounts_found=len(leaking),
        total_recoverable_usd=round(sum(f.recoverable_usd for f in leaking), 2),
        draft_notices_queued=len(drafts),
        duplicates_skipped=dups,
        audit_chain_valid=store.verify_audit_chain(),
        findings=findings,
    )
