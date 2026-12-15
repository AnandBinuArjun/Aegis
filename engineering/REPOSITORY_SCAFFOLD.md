# Repository scaffold

**Version:** 0.1 | **Status:** Proposed engineering baseline, not validated for live emergency use.

UK adult institutional pilot first; India expansion requires separate approval. Requirements are normative proposals, not claims of implementation or certification. Direct emergency calling must remain available; never promise rescue.

```text
apps/mobile/
apps/operator-console/
services/core-api/
services/worker/
packages/event-contracts/
packages/device-sdk/
packages/partner-adapters/
infra/terraform/
tests/unit/
tests/integration/
tests/e2e/
tests/safety/
docs/
.github/workflows/
```
## Local workflow
Provide .env.example with placeholders, Docker Compose for PostgreSQL and mock queue, seed script with synthetic identities, Make targets lint/test/dev. CI runs format, type checks, unit/integration tests, dependency and secret scans. Never seed real user records.
## Branch policy
Protected main, reviewed PRs, signed release artifacts, migration checks, CODEOWNERS for safety-critical modules. Scaffold is proposed, not generated application code.
