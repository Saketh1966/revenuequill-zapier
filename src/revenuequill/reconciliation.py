"""Usage-metered billing reconciliation, zombie discount & involuntary churn recovery."""

from __future__ import annotations

import hashlib
import random

from revenuequill.models import BillingSubscriptionRecord, LeakageFinding


def reconcile_subscription_billing(rec: BillingSubscriptionRecord) -> LeakageFinding:
    """Compute true billable amount vs actual invoiced USD and prepare draft notices."""
    extra_seats = max(0, rec.active_provisioned_seats - rec.contracted_included_seats)
    seat_overage_usd = extra_seats * rec.seat_overage_rate_usd
    api_overage_usd = rec.metered_api_events_millions * rec.api_overage_rate_usd_per_m
    gross_expected = rec.contracted_base_usd + seat_overage_usd + api_overage_usd

    active_discount = 0.0 if rec.promo_expired else (rec.promo_discount_pct / 100.0)
    expected_bill = round(gross_expected * (1.0 - active_discount), 2)

    reasons: list[str] = []
    if extra_seats > 0 and rec.invoiced_amount_usd < expected_bill - 1.0:
        reasons.append(f"Unbilled seat overage (+{extra_seats} seats)")
    if rec.metered_api_events_millions > 0 and rec.invoiced_amount_usd < expected_bill - 1.0:
        reasons.append(
            f"Unbilled metered API usage ({rec.metered_api_events_millions}M events)"
        )
    if rec.promo_expired and rec.promo_discount_pct > 0 and rec.invoiced_amount_usd < expected_bill:
        reasons.append(f"Expired {rec.promo_discount_pct:.0f}% promo discount still applied")
    if rec.payment_status == "FAILED_CARD_SOFT":
        reasons.append("Involuntary soft card decline awaiting recovery draft")

    if rec.payment_status == "FAILED_CARD_SOFT":
        recoverable = expected_bill
    else:
        recoverable = max(0.0, round(expected_bill - rec.invoiced_amount_usd, 2))

    fid = "REV-" + hashlib.sha1(rec.account_id.encode()).hexdigest()[:8].upper()
    if recoverable > 25.0:
        draft = (
            f"[DRAFT ONLY] Account {rec.customer_name} ({rec.account_id}): "
            f"Reconciled charge ${expected_bill:,.2f} vs invoiced ${rec.invoiced_amount_usd:,.2f} "
            f"(${recoverable:,.2f} recoverable). Reasons: {'; '.join(reasons)}."
        )
        return LeakageFinding(
            finding_id=fid,
            account_id=rec.account_id,
            customer_name=rec.customer_name,
            expected_bill_usd=expected_bill,
            invoiced_amount_usd=rec.invoiced_amount_usd,
            recoverable_usd=recoverable,
            leakage_reasons=reasons,
            communication_mode="DRAFT_ONLY_QUEUED",
            draft_message=draft,
        )

    return LeakageFinding(
        finding_id=fid,
        account_id=rec.account_id,
        customer_name=rec.customer_name,
        expected_bill_usd=expected_bill,
        invoiced_amount_usd=rec.invoiced_amount_usd,
        recoverable_usd=0.0,
        leakage_reasons=[],
        communication_mode="NO_ACTION",
    )


def generate_synthetic_billing_ledger(
    seed: int = 42, count: int = 80
) -> tuple[list[BillingSubscriptionRecord], float]:
    """Generate synthetic SaaS subscriptions mixing clean renewals & revenue leakage traps."""
    rng = random.Random(seed)
    records: list[BillingSubscriptionRecord] = []
    planted_leakage_total = 0.0

    for idx in range(count):
        acc_id = f"ACCT-{seed}-{idx:04d}"
        base = round(rng.uniform(400.0, 2200.0), 2)
        mod = idx % 5
        if mod == 0:
            # Unbilled seat overage (+12 seats un-synced from Okta)
            seats_inc, seats_act = 10, 22
            invoiced = base
            api_m, promo, expired, pay = 0.0, 0.0, False, "PAID"
            planted_leakage_total += 12 * 45.0
        elif mod == 1:
            # Zombie promo discount expired 60 days ago still deducting 40%
            seats_inc, seats_act = 10, 10
            api_m, promo, expired, pay = 0.0, 40.0, True, "PAID"
            invoiced = round(base * 0.60, 2)
            planted_leakage_total += round(base - invoiced, 2)
        elif mod == 2 and idx % 10 == 2:
            # Failed card soft decline requiring draft dunning
            seats_inc, seats_act = 15, 15
            api_m, promo, expired, pay = 2.0, 0.0, False, "FAILED_CARD_SOFT"
            invoiced = round(base + 240.0, 2)
            planted_leakage_total += invoiced
        else:
            # Healthy exact invoice
            seats_inc, seats_act = 10, 10
            api_m, promo, expired, pay = 1.0, 0.0, False, "PAID"
            invoiced = round(base + 120.0, 2)

        records.append(
            BillingSubscriptionRecord(
                account_id=acc_id,
                customer_name=f"SynthCorp Client {idx:03d}",
                contracted_base_usd=base,
                contracted_included_seats=seats_inc,
                active_provisioned_seats=seats_act,
                metered_api_events_millions=api_m,
                promo_discount_pct=promo,
                promo_expired=expired,
                invoiced_amount_usd=invoiced,
                payment_status=pay,  # type: ignore[arg-type]
            )
        )
    return records, round(planted_leakage_total, 2)


def naive_invoice_pass_through_recovery(records: list[BillingSubscriptionRecord]) -> float:
    """Naive RevOps baseline: trusts invoice totals & recovers $0 without cross-metering."""
    return 0.0
