# Dependency Register

**Version:** 0.1 | **Status:** Proposed baseline.

| Dependency | Type | Purpose | Environment | Live Pilot Approval Required? |
|---|---|---|---|---|
| Python 3.12+ / FastAPI / Pydantic | Runtime | Core backend REST API & validation | Local / Staging / Prod | No (run SCA/pip-audit) |
| SQLAlchemy 2.x / Alembic | Data | ORM & schema migrations | Local / Staging / Prod | No |
| PostgreSQL 16 + PostGIS | Database | Authoritative durable storage & RLS | Docker / AWS RDS `eu-west-2` | Yes (Multi-AZ PITR) |
| SQLite (`aiosqlite`) | Dev/Test DB | Local standalone execution & tests | Local / CI unit | Never for production |
| Redis | Cache | Non-authoritative rate limiting/cache | Docker / Staging / Prod | No |
| AWS SQS / S3 / KMS / Secrets Manager | Cloud | Queue, encrypted evidence, keys, secrets | AWS London (`eu-west-2`) | Yes (security review) |
| Contracted UK Monitoring Partner (BS 8484/9518 review) | External | Human response & escalation | Simulated only today | **YES — HARD BLOCKER** |
| SMS / Push Providers (APNs, FCM, UK SMS) | External | Notifications & consented fallback | Simulated only today | Yes |
| Stripe (test mode) | Commercial | Subscription billing & webhooks | Sandbox only | Yes (non-blocking for SOS) |
| Next.js / React / TypeScript / Tailwind | Frontend | Website & Command / Enterprise / Guardian portals | Local / Prod | No |
| Expo / React Native / Swift / Kotlin | Mobile | AEGIS Personal mobile & wearable apps | Scaffold only | Yes (physical device lab) |
| Independent Penetration Test Firm | Assurance | External security assessment | Pre-pilot | **YES — HARD BLOCKER** |
