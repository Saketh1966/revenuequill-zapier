"""FastAPI gateway for RevenueQuill billing reconciliation, draft dunning & Zapier hooks."""

from __future__ import annotations

import hmac
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, status

from revenuequill.config import Settings, get_settings
from revenuequill.models import ZapierReconciliationSummary
from revenuequill.reconciliation import generate_synthetic_billing_ledger
from revenuequill.store import RevenueQuillStore
from revenuequill.zapier_runner import (
    ZapierSpecValidation,
    execute_zapier_reconciliation_locally,
    validate_zapier_specs,
)


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    store = RevenueQuillStore(cfg.db_path)

    app = FastAPI(
        title="RevenueQuill — RevOps Billing Reconciliation & Zapier API",
        version="0.1.0",
        description="Unbilled overage, zombie discount & failed-payment draft recovery API.",
    )
    app.state.settings = cfg
    app.state.store = store

    def verify_api_key(x_api_key: str | None = Header(default=None)) -> None:
        if x_api_key is None or not hmac.compare_digest(x_api_key, cfg.api_key):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing X-API-Key header",
            )

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": "0.1.0",
            "subscriptions_tracked": len(store.list_subscriptions()),
            "draft_only_mode": cfg.draft_only_dunning,
            "audit_chain_valid": store.verify_audit_chain(),
        }

    @app.post("/seed", dependencies=[Depends(verify_api_key)])
    def seed_subscriptions(seed: int = 42, count: int = 80) -> dict[str, Any]:
        recs, planted = generate_synthetic_billing_ledger(seed=seed, count=count)
        store.reset()
        store.upsert_subscriptions(recs)
        store.append_audit_event(
            ref_id="BILLING-SEED",
            event_type="SYNTHETIC_LEDGER_SEEDED",
            actor="api",
            payload={"accounts": len(recs), "planted_leakage_usd": planted},
        )
        return {"accounts_seeded": len(recs), "planted_leakage_usd": planted}

    @app.post(
        "/reconciliation/run",
        response_model=ZapierReconciliationSummary,
        dependencies=[Depends(verify_api_key)],
    )
    def run_reconciliation(run_id: str = "API-ZAP-01") -> ZapierReconciliationSummary:
        return execute_zapier_reconciliation_locally(store, run_id=run_id)

    @app.get("/zapier/validate", response_model=ZapierSpecValidation)
    def validate_zapier() -> ZapierSpecValidation:
        zap_dir = Path(__file__).resolve().parents[2] / "automation/zapier"
        return validate_zapier_specs(zap_dir)

    @app.get("/audit")
    def get_audit(limit: int = 50) -> dict[str, Any]:
        return {
            "chain_valid": store.verify_audit_chain(),
            "events": store.list_audit_events(limit=limit),
        }

    return app


app = create_app()
