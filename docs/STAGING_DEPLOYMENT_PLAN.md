# Synthetic-Only Staging Deployment Plan (AWS London `eu-west-2`)

**Status:** **PLAN ONLY — DO NOT CREATE PAID RESOURCES OR DEPLOY WITHOUT APPROVAL.**

## Target Topology
- AWS region: `eu-west-2` (London)
- Compute: ECS Fargate (private subnets, non-root `backend/Dockerfile`)
- Database: Amazon RDS PostgreSQL 16 + PostGIS (private subnets, Multi-AZ, PITR, `aegis_app` non-owner role with `postgres_rls.sql`)
- Cache: Amazon ElastiCache Redis (for `RedisSlidingWindowBackend`)
- Evidence: S3 with KMS SSE + versioning + public access block (`infrastructure/terraform/main.tf`)
- Queue: SQS + DLQ (KMS encrypted)
- Secrets: AWS Secrets Manager (`JWT_SECRET_KEY`, `EVIDENCE_MASTER_KEY_B64`, `WEBHOOK_SIGNING_SECRET`, `PARTNER_CALLBACK_SECRET`)
- Safety flags in staging:
  - `LIVE_EMERGENCY_INTEGRATIONS_ENABLED=false`
  - `INDIA_ACTIVATION_ENABLED=false`
  - `AI_FEATURES_ENABLED=false`
  - `SIMULATION_MODE=true`
  - `AUTO_CREATE_SCHEMA=false`

## Rollback Procedure
1. Stop deployment rollout; revert ECS task definition to previous verified image digest.
2. Preserve RDS state (no destructive downgrades without backup snapshot).
3. Run `POST /api/v1/system/reconcile-stuck` to review any intermediate P0/P1 events.
4. Verify `/health`, `/ready`, and `GET /api/v1/audit/verify-chain`.
