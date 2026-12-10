# Architecture — RevenueQuill

```mermaid
flowchart TB
    ZAP["Zapier Platform Specs\n(zapier_app_definition.json + revenue_leakage_recovery.zap.json)"]
    API["FastAPI Gateway (X-API-Key Protected)"]
    REC["Billing Reconciliation Engine\n(Seats + Metered API + Zombie Discounts + Draft Dunning)"]
    DB[("SQLite WAL Store\nSubscriptions + Findings + SHA-256 Chain")]

    ZAP --> API --> REC --> DB
```
