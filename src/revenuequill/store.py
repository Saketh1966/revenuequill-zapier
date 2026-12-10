"""SQLite WAL RevOps store for billing accounts, reconciliation findings & SHA-256 chain."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

from revenuequill.models import BillingSubscriptionRecord, LeakageFinding, utc_now_iso


class RevenueQuillStore:
    """Persistent RevOps billing reconciliation & tamper-evident audit store."""

    def __init__(self, db_path: str = "data/revenuequill.db") -> None:
        self.db_path = db_path
        self._mem_conn: sqlite3.Connection | None = None
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        if self.db_path == ":memory:":
            if self._mem_conn is None:
                self._mem_conn = sqlite3.connect(":memory:", check_same_thread=False)
                self._mem_conn.row_factory = sqlite3.Row
            return self._mem_conn
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _close(self, conn: sqlite3.Connection) -> None:
        if self.db_path != ":memory:":
            conn.close()

    def _init_schema(self) -> None:
        conn = self._connect()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS subscriptions (
                    account_id TEXT PRIMARY KEY,
                    customer_name TEXT NOT NULL,
                    contracted_base_usd REAL NOT NULL,
                    contracted_included_seats INTEGER NOT NULL,
                    active_provisioned_seats INTEGER NOT NULL,
                    seat_overage_rate_usd REAL NOT NULL,
                    metered_api_events_millions REAL NOT NULL,
                    api_overage_rate_usd_per_m REAL NOT NULL,
                    promo_discount_pct REAL NOT NULL,
                    promo_expired INTEGER NOT NULL,
                    invoiced_amount_usd REAL NOT NULL,
                    payment_status TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS reconciliation_findings (
                    run_key TEXT PRIMARY KEY,
                    account_id TEXT NOT NULL,
                    finding_json TEXT NOT NULL,
                    recorded_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit_events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    ref_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    prev_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            conn.commit()
        finally:
            self._close(conn)

    def reset(self) -> None:
        conn = self._connect()
        try:
            conn.executescript(
                """
                DELETE FROM subscriptions;
                DELETE FROM reconciliation_findings;
                DELETE FROM audit_events;
                """
            )
            conn.commit()
        finally:
            self._close(conn)

    def upsert_subscriptions(self, items: list[BillingSubscriptionRecord]) -> None:
        conn = self._connect()
        try:
            conn.executemany(
                """
                INSERT INTO subscriptions (
                    account_id, customer_name, contracted_base_usd, contracted_included_seats,
                    active_provisioned_seats, seat_overage_rate_usd, metered_api_events_millions,
                    api_overage_rate_usd_per_m, promo_discount_pct, promo_expired,
                    invoiced_amount_usd, payment_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(account_id) DO UPDATE SET
                    active_provisioned_seats=excluded.active_provisioned_seats,
                    invoiced_amount_usd=excluded.invoiced_amount_usd,
                    payment_status=excluded.payment_status
                """,
                [
                    (
                        s.account_id,
                        s.customer_name,
                        s.contracted_base_usd,
                        s.contracted_included_seats,
                        s.active_provisioned_seats,
                        s.seat_overage_rate_usd,
                        s.metered_api_events_millions,
                        s.api_overage_rate_usd_per_m,
                        s.promo_discount_pct,
                        int(s.promo_expired),
                        s.invoiced_amount_usd,
                        s.payment_status,
                    )
                    for s in items
                ],
            )
            conn.commit()
        finally:
            self._close(conn)

    def list_subscriptions(self) -> list[BillingSubscriptionRecord]:
        conn = self._connect()
        try:
            rows = conn.execute("SELECT * FROM subscriptions ORDER BY account_id").fetchall()
            return [
                BillingSubscriptionRecord(
                    account_id=r["account_id"],
                    customer_name=r["customer_name"],
                    contracted_base_usd=r["contracted_base_usd"],
                    contracted_included_seats=r["contracted_included_seats"],
                    active_provisioned_seats=r["active_provisioned_seats"],
                    seat_overage_rate_usd=r["seat_overage_rate_usd"],
                    metered_api_events_millions=r["metered_api_events_millions"],
                    api_overage_rate_usd_per_m=r["api_overage_rate_usd_per_m"],
                    promo_discount_pct=r["promo_discount_pct"],
                    promo_expired=bool(r["promo_expired"]),
                    invoiced_amount_usd=r["invoiced_amount_usd"],
                    payment_status=r["payment_status"],
                )
                for r in rows
            ]
        finally:
            self._close(conn)

    def get_finding(self, run_key: str) -> LeakageFinding | None:
        conn = self._connect()
        try:
            r = conn.execute(
                "SELECT finding_json FROM reconciliation_findings WHERE run_key = ?", (run_key,)
            ).fetchone()
            return LeakageFinding.model_validate_json(r["finding_json"]) if r else None
        finally:
            self._close(conn)

    def save_finding(self, run_key: str, finding: LeakageFinding) -> None:
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO reconciliation_findings (run_key, account_id, finding_json, recorded_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(run_key) DO UPDATE SET
                    finding_json=excluded.finding_json
                """,
                (run_key, finding.account_id, finding.model_dump_json(), utc_now_iso()),
            )
            conn.commit()
        finally:
            self._close(conn)

    def append_audit_event(
        self, ref_id: str, event_type: str, actor: str, payload: dict[str, Any]
    ) -> str:
        conn = self._connect()
        try:
            last = conn.execute(
                "SELECT event_hash FROM audit_events ORDER BY seq DESC LIMIT 1"
            ).fetchone()
            prev_hash = last["event_hash"] if last else "GENESIS_0000000000"
            created_at = utc_now_iso()
            payload_json = json.dumps(payload, sort_keys=True)
            raw = f"{prev_hash}|{ref_id}|{event_type}|{actor}|{payload_json}|{created_at}"
            event_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
            conn.execute(
                """
                INSERT INTO audit_events (
                    ref_id, event_type, actor, payload_json, prev_hash, event_hash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (ref_id, event_type, actor, payload_json, prev_hash, event_hash, created_at),
            )
            conn.commit()
            return event_hash
        finally:
            self._close(conn)

    def verify_audit_chain(self) -> bool:
        conn = self._connect()
        try:
            rows = conn.execute("SELECT * FROM audit_events ORDER BY seq ASC").fetchall()
            expected_prev = "GENESIS_0000000000"
            for r in rows:
                if r["prev_hash"] != expected_prev:
                    return False
                raw = (
                    f"{r['prev_hash']}|{r['ref_id']}|{r['event_type']}|"
                    f"{r['actor']}|{r['payload_json']}|{r['created_at']}"
                )
                if hashlib.sha256(raw.encode("utf-8")).hexdigest() != r["event_hash"]:
                    return False
                expected_prev = r["event_hash"]
            return True
        finally:
            self._close(conn)

    def list_audit_events(self, limit: int = 100) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM audit_events ORDER BY seq DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            self._close(conn)
