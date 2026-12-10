# Career & Interview Preparation — RevenueQuill

## ATS-Friendly Resume Bullet Points

- Built **RevenueQuill**, an automated RevOps billing reconciliation platform pairing **Zapier App Platform specs & Workflow Zaps**, Python 3.12, FastAPI, and SQLite WAL (**89%** total test coverage, **98–100%** on core reconciliation/API/Zapier runner).
- Engineered multi-factor billing verification auditing contracted seat limits, metered API events, expired promo coupons, and soft card declines—recovering **100.0%** (**\$42,975.33/mo**) of planted leakage across 120 SaaS accounts in **5.79 ms** vs. **\$0.00** naive pass-through.
- Enforced draft-only communication safety gates (`60` draft notices queued without auto-charging), run-key replay deduplication (`50/50` skipped), constant-time API auth, and SHA-256 tamper-evident audit chains.

## 20 Technical Interview Questions & Answers

1. **What causes silent SaaS revenue leakage in B2B billing?** Identity providers provision extra seats or promotional coupons expire silently while Stripe/ERP recurring invoice amounts remain stale.
2. **Why enforce `draft_only_dunning=True` by default?** Automated emails falsely accusing a key enterprise account of underpaying risk high churn; RevOps review of queued drafts eliminates bad sends cleanly.
3. **Why select Zapier for RevOps leakage notifications?** Sales, Finance, and Customer Success teams already automate Slack/CRM/Gmail tasks in Zapier, making Zapier webhooks + Filters + Draft actions natural for RevOps.
4. **How does RevenueQuill handle material thresholds?** Zapier `Filter` and the Python engine apply a `> $25.00` threshold so minor rounding pennies never flood finance review queues.
5. **What does `promo_expired` check?** Re-computes gross expected billing with `0%` discount once promotional end dates lapse (`zombie discount` detection).
6. **How is soft card decline (`FAILED_CARD_SOFT`) modeled?** Marks the entire expected invoice total as `recoverable_usd` needing draft card-update outreach rather than writing off failed renewals as churned.
7. **Why replace `ClientOrbit` with `RevenueQuill`?** Customer support/CX flows overlapped `novamart` and `product-pulse`; metered RevOps billing added crisp FinOps novelty.
8. **How are duplicate invoice webhook replays avoided?** Persisted `reconciliation_findings` keys (`run_id:account_id`) return cached results on replay (`50/50` deduplicated cleanly).
9. **What proves audit log tamper resistance?** SHA-256 chain links fail `verify_audit_chain()` on any silent SQLite edit.
10. **How is FastAPI write access guarded?** `hmac.compare_digest` check against `X-API-Key`.
11. **What validates the Zapier JSON definitions locally?** `validate_zapier_specs` parses `zapier_app_definition.json` and `revenue_leakage_recovery.zap.json` confirming auth, triggers, creates, 3 steps, and `draft_only=True`.
12. **Could Stripe Tax or multi-currency credits plug in cleanly?** Yes—converting line items via locked invoice FX rates inside `reconcile_subscription_billing` scales directly.
13. **What happens on `recoverable_usd <= 25.0`?** Emits `NO_ACTION` cleanly with `0.0` queued drafts to keep signal-to-noise high.
14. **How are soft vs hard involuntary declines handled in production?** Soft declines schedule staggered retry drafts, whereas expired cards route account managers to collect updated payment tokens.
15. **What were the headline benchmark results?** `$42,975.33/mo` caught across 120 accounts (`100.0%` recall) in `5.79 ms`.
16. **How is Zapier cloud non-execution disclosed honestly?** Live Zap execution on `zapier.com` is marked unverified without Zapier credentials while specs & local Python engine run cleanly.
17. **What are trade-offs vs Ordway / Zuora Billing?** Full billing engines replace invoicing cores cleanly, whereas RevenueQuill sits lightly beside existing Stripe/NetSuite setups catching drift via Zapier.
18. **Why keep `sqlite3.Connection` cached on `:memory:`?** Ensures fast self-contained unit tests never hit split ephemeral connections.
19. **Could Okta / Workday SCIM feeds drive `active_provisioned_seats` automatically?** Yes—updating `subscriptions.active_provisioned_seats` nightly before the Zapier reconciliation trigger closes the provisioning loop.
20. **How does the Streamlit dashboard aid Finance Ops?** Ranks leakage accounts cleanly alongside exact dollar breakdown and reviewable draft text.
