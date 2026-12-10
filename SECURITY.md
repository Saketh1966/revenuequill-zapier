# Security & Financial Controls — RevenueQuill

| Control | Implementation | Verification Status |
| :--- | :--- | :--- |
| API Authentication | Constant-time `hmac.compare_digest` check against `X-API-Key` | Verified (`401` on `/seed` without key) |
| Draft-Only Outreach Safety | `REVENUEQUILL_DRAFT_ONLY_DUNNING=true` ensures zero unreviewed emails or auto-charges | Verified (`DRAFT_ONLY_QUEUED` on all `60` leakage findings) |
| Per-Run Idempotency | Evaluates each `run_id:account_id` once safely skipping replays | Verified (`50/50` skipped) |
| Tamper-Evident Audit | Linked SHA-256 hash chain catches silent SQL mutations immediately | Verified |
