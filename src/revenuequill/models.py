"""Pydantic v2 contracts for SaaS billing accounts, usage metering & revenue reconciliation."""

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    """Return UTC ISO-8601 timestamp."""
    return datetime.now(tz=UTC).isoformat()


class BillingSubscriptionRecord(BaseModel):
    """Synthetic B2B SaaS subscription, metered telemetry & invoice state."""

    account_id: str = Field(..., min_length=3)
    customer_name: str
    contracted_base_usd: float = Field(..., ge=0.0)
    contracted_included_seats: int = Field(..., ge=1)
    active_provisioned_seats: int = Field(..., ge=1)
    seat_overage_rate_usd: float = Field(default=45.0, ge=0.0)
    metered_api_events_millions: float = Field(default=0.0, ge=0.0)
    api_overage_rate_usd_per_m: float = Field(default=120.0, ge=0.0)
    promo_discount_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    promo_expired: bool = False
    invoiced_amount_usd: float = Field(..., ge=0.0)
    payment_status: Literal["PAID", "FAILED_CARD_SOFT", "UNBILLED"] = "PAID"


class LeakageFinding(BaseModel):
    """Reconciled underbilling, zombie discount, or failed-payment recovery finding."""

    finding_id: str
    account_id: str
    customer_name: str
    expected_bill_usd: float
    invoiced_amount_usd: float
    recoverable_usd: float
    leakage_reasons: list[str]
    communication_mode: Literal["DRAFT_ONLY_QUEUED", "NO_ACTION"]
    draft_message: str | None = None


class ZapierReconciliationSummary(BaseModel):
    """End-to-end Zapier workflow reconciliation summary."""

    run_id: str
    accounts_audited: int
    leakage_accounts_found: int
    total_recoverable_usd: float
    draft_notices_queued: int
    duplicates_skipped: int
    audit_chain_valid: bool
    findings: list[LeakageFinding]
