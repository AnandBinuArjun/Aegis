# Controlled Pilot Deployment Guide (AWS London `eu-west-2`)

**Version:** 0.1 | **Status:** Proposed blueprint — **DO NOT** deploy for live users until release gates G01–G15 in [RELEASE_READINESS.md](../RELEASE_READINESS.md) are signed off.

## Reference Architecture

```mermaid
flowchart TD
    Users["AEGIS Personal / Command / Enterprise / Guardian"] --> WAF["AWS WAF + TLS"]
    WAF --> API["FastAPI ECS/Fargate (eu-west-2)"]
    API --> RDS[("Amazon RDS PostgreSQL 16 + PostGIS\nMulti-AZ + PITR + RLS")]
    API --> S3[("Amazon S3 Evidence\nKMS SSE + Versioning")]
    API --> SQS["AWS SQS + DLQ (KMS)"]
    SQS --> Worker["Outbox / Notification Worker"]
    Worker --> Partner["Contracted Monitoring Partner\n(HMAC callbacks)"]
    API --> Redis[("Redis Cache\n(Non-authoritative)")]
```

## Disaster Recovery Flow

```mermaid
flowchart LR
    Detect["Detect Outage / Lag"] --> Declare["Declare Severity & Notify Ops"]
    Declare --> Fallback["Manual Partner Fallback SOP\n(999/112 always available)"]
    Fallback --> Restore["Restore RDS PITR & Infra"]
    Restore --> Reconcile["Reconcile Pending Outbox Events\n(Operator review before replay)"]
    Reconcile --> Review["Post-Incident Review"]
```

## Mandatory Pre-Pilot Controls
1. Provision separate AWS accounts for `staging` (simulator only) and `pilot` (approved institutional coverage).
2. Store all secrets in AWS Secrets Manager (`JWT_SECRET_KEY`, `EVIDENCE_MASTER_KEY_B64`, `WEBHOOK_SIGNING_SECRET`, `PARTNER_CALLBACK_SECRET`).
3. Apply Alembic migrations (`alembic upgrade head`) and execute `infrastructure/docker/postgres_rls.sql` with a non-owner application DB role.
4. Keep `INDIA_ACTIVATION_ENABLED=false` and `AI_FEATURES_ENABLED=false` unless separately approved.
5. Keep `LIVE_EMERGENCY_INTEGRATIONS_ENABLED=false` until a signed monitoring partner contract and written approval token exist.
