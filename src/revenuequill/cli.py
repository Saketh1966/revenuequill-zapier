"""Typer CLI for RevenueQuill RevOps reconciliation & Zapier spec validation."""

from __future__ import annotations

import json
from pathlib import Path

import typer
import uvicorn

from revenuequill.config import get_settings
from revenuequill.reconciliation import generate_synthetic_billing_ledger
from revenuequill.store import RevenueQuillStore
from revenuequill.zapier_runner import (
    execute_zapier_reconciliation_locally,
    validate_zapier_specs,
)

app = typer.Typer(help="RevenueQuill — SaaS Billing Reconciliation & Zapier CLI")


@app.command()
def seed(seed_value: int = 42, count: int = 80) -> None:
    """Seed synthetic B2B SaaS subscription invoices & metered telemetry."""
    store = RevenueQuillStore(get_settings().db_path)
    recs, planted = generate_synthetic_billing_ledger(seed=seed_value, count=count)
    store.reset()
    store.upsert_subscriptions(recs)
    typer.echo(json.dumps({"accounts": len(recs), "planted_leakage_usd": planted}, indent=2))


@app.command("validate-zapier")
def validate_zapier(zap_dir: Path = Path("automation/zapier")) -> None:
    """Validate Zapier CLI app definition & workflow step schemas."""
    rep = validate_zapier_specs(zap_dir)
    typer.echo(rep.model_dump_json(indent=2))
    if not rep.is_valid_zapier_spec:
        raise typer.Exit(code=1)


@app.command("run-reconciliation")
def run_reconciliation(run_id: str = "CLI-ZAP-01") -> None:
    """Execute billing reconciliation & draft-only dunning locally."""
    store = RevenueQuillStore(get_settings().db_path)
    res = execute_zapier_reconciliation_locally(store, run_id=run_id)
    typer.echo(res.model_dump_json(indent=2, exclude={"findings"}))


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Launch RevenueQuill FastAPI server."""
    uvicorn.run("revenuequill.api:app", host=host, port=port, reload=False)
