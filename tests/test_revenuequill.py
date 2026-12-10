"""Tests for RevenueQuill Zapier specs, billing leakage detection, draft mode & API."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from revenuequill.api import create_app
from revenuequill.cli import app as cli_app
from revenuequill.config import Settings
from revenuequill.reconciliation import (
    generate_synthetic_billing_ledger,
    naive_invoice_pass_through_recovery,
)
from revenuequill.store import RevenueQuillStore
from revenuequill.zapier_runner import (
    execute_zapier_reconciliation_locally,
    validate_zapier_specs,
)


def test_zapier_specs_valid() -> None:
    root = Path(__file__).resolve().parent.parent
    rep = validate_zapier_specs(root / "automation/zapier")
    assert rep.is_valid_zapier_spec is True
    assert rep.draft_only_enforced is True
    assert rep.zap_steps_count == 3


def test_leakage_recovery_draft_mode_and_idempotency() -> None:
    store = RevenueQuillStore(":memory:")
    recs, planted_total = generate_synthetic_billing_ledger(seed=42, count=50)
    store.upsert_subscriptions(recs)

    assert naive_invoice_pass_through_recovery(recs) == 0.0

    summary = execute_zapier_reconciliation_locally(store, run_id="TEST-REV-1")
    assert summary.accounts_audited == 50
    assert summary.leakage_accounts_found == 25
    assert summary.draft_notices_queued == 25
    assert abs(summary.total_recoverable_usd - planted_total) < 0.5
    assert all(
        f.communication_mode == "DRAFT_ONLY_QUEUED"
        for f in summary.findings
        if f.recoverable_usd > 0
    )

    replay = execute_zapier_reconciliation_locally(store, run_id="TEST-REV-1")
    assert replay.duplicates_skipped == 50
    assert replay.audit_chain_valid is True


def test_api_security_cli_and_tamper_detection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "rq_api.db"
    cfg = Settings(db_path=str(db_file), api_key="rq-secret-key")
    client = TestClient(create_app(cfg))

    assert client.get("/health").status_code == 200
    assert client.get("/zapier/validate").json()["is_valid_zapier_spec"] is True
    assert client.post("/seed").status_code == 401
    assert (
        client.post("/seed?seed=42&count=20", headers={"X-API-Key": "rq-secret-key"}).status_code
        == 200
    )

    rec = client.post(
        "/reconciliation/run?run_id=API-ZAP-1", headers={"X-API-Key": "rq-secret-key"}
    )
    assert rec.status_code == 200
    assert rec.json()["accounts_audited"] == 20
    assert client.get("/audit").json()["chain_valid"] is True

    monkeypatch.setenv("REVENUEQUILL_DB_PATH", str(tmp_path / "cli_rq.db"))
    runner = CliRunner()
    assert runner.invoke(cli_app, ["validate-zapier"]).exit_code == 0
    assert runner.invoke(cli_app, ["seed", "--count", "10"]).exit_code == 0

    with sqlite3.connect(db_file) as conn:
        conn.execute("UPDATE audit_events SET actor = 'tamper' WHERE seq = 1")
        conn.commit()
    assert RevenueQuillStore(str(db_file)).verify_audit_chain() is False
