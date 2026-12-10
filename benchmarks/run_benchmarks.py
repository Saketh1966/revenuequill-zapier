"""Benchmarks comparing RevenueQuill billing leakage recovery vs Naive invoice pass-through."""

from __future__ import annotations

import json
import time
from pathlib import Path

import matplotlib.pyplot as plt

from revenuequill.reconciliation import (
    generate_synthetic_billing_ledger,
    naive_invoice_pass_through_recovery,
)
from revenuequill.store import RevenueQuillStore
from revenuequill.zapier_runner import (
    execute_zapier_reconciliation_locally,
    validate_zapier_specs,
)


def run_benchmarks() -> dict[str, object]:
    root = Path(__file__).resolve().parent.parent
    img_dir = root / "docs" / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    out_json = root / "benchmarks" / "benchmark_results.json"

    store = RevenueQuillStore(":memory:")
    recs, planted_leakage = generate_synthetic_billing_ledger(seed=42, count=120)
    store.upsert_subscriptions(recs)

    t0 = time.perf_counter()
    summary = execute_zapier_reconciliation_locally(store, run_id="BM-ZAP-120")
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    naive_rec = naive_invoice_pass_through_recovery(recs)
    recall_pct = round((summary.total_recoverable_usd / max(1.0, planted_leakage)) * 100.0, 2)

    metrics = {
        "accounts_audited": len(recs),
        "reconciliation_latency_ms": latency_ms,
        "planted_revenue_leakage_usd": planted_leakage,
        "revenuequill_recoverable_usd": summary.total_recoverable_usd,
        "naive_pass_through_recoverable_usd": naive_rec,
        "leakage_capture_pct": min(100.0, recall_pct),
        "draft_notices_queued": summary.draft_notices_queued,
        "audit_chain_valid": summary.audit_chain_valid,
        "zapier_specs_valid": validate_zapier_specs(
            root / "automation/zapier"
        ).is_valid_zapier_spec,
    }
    out_json.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    fig, ax = plt.subplots(figsize=(7.6, 4.3))
    cats = ["RevenueQuill\n(Metered Reconciliation)", "Naive Baseline\n(Invoice Pass-Through)"]
    vals = [summary.total_recoverable_usd, naive_rec]
    bars = ax.bar(cats, vals, color=["#f97316", "#64748b"], width=0.45)
    ax.set_ylabel("Recoverable Monthly Revenue (USD)")
    ax.set_ylim(0, max(vals) * 1.2)
    ax.set_title(f"Monthly Revenue Leakage Detected Across {len(recs)} SaaS Subscriptions")
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    for b, v in zip(bars, vals, strict=True):
        ax.text(
            b.get_x() + b.get_width() / 2,
            v + max(vals) * 0.02,
            f"${v:,.2f}",
            ha="center",
            fontsize=10,
            fontweight="bold",
        )
    plt.tight_layout()
    plt.savefig(img_dir / "revenue_leakage_recovery.png", dpi=150)
    plt.close(fig)

    print(json.dumps(metrics, indent=2))
    return metrics


if __name__ == "__main__":
    run_benchmarks()
