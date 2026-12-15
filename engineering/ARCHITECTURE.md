# System architecture

**Version:** 0.1 | **Status:** Proposed engineering baseline, not validated for live emergency use.

UK adult institutional pilot first; India expansion requires separate approval. Requirements are normative proposals, not claims of implementation or certification. Direct emergency calling must remain available; never promise rescue.

## Decisions
React Native with native Swift/Kotlin adapters; Next.js operator console; FastAPI modular monolith; PostgreSQL/PostGIS; SQS durable worker queue; S3/KMS evidence; OIDC; Terraform on AWS London region. Separate production and sandbox accounts. Revisit stack after load and team assessment.
```mermaid
flowchart TD
 A[Mobile and watch] --> B[API gateway]
 B --> C[Incident service]
 C --> D[(PostgreSQL + outbox)]
 D --> E[Queue worker]
 E --> F[Operator console]
 E --> G[Partner adapter]
 C --> H[Evidence service]
 H --> I[(Encrypted object store)]
 E --> J[Notification adapters]
```
## Boundaries
Identity, consent, incidents, evidence, notifications and partner adapters are modules, not initially separate services. Transactional outbox prevents committed events being lost before publication. Consumers are idempotent; dead letters page operations and require replay review.
## Failure model
Database unavailable: no success acknowledgement. Queue unavailable: outbox retains work and alerts on age. Push failure: use configured fallback where lawful and supported. AI unavailable: no effect on SOS. Partner unavailable: operator sees failure and follows approved fallback.
## Data flow
Device submits minimal event; location is optional with timestamp and accuracy; operator receives scoped access; partner receives minimum necessary details; evidence is isolated from ordinary telemetry. No coordinates in application logs.
