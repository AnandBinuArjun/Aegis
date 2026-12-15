# Engineering agent instructions

**Version:** 0.1 | **Status:** Proposed engineering baseline, not validated for live emergency use.

UK adult institutional pilot first; India expansion requires separate approval. Requirements are normative proposals, not claims of implementation or certification. Direct emergency calling must remain available; never promise rescue.

## Rules
- Read PRD, SECURITY, THREAT_MODEL, API_CONTRACTS and OPERATIONAL_SAFETY_CASE before editing code.
- Never connect development environments to emergency services or real monitoring queues. Use explicit sandbox credentials and synthetic fixtures.
- Implement small vertical slices with migrations, unit tests, integration tests and documentation. Never fabricate test results.
- Do not introduce continuous tracking, covert recording, unrestricted guardian access or AI suppression of SOS.
- Keep emergency ingestion independent of analytics, billing and AI. Use durable commits before acknowledgement.
- Require code review for auth, routing, cryptography, retention and device permissions.
## Definition of done
Tests run with recorded commands/results; threat model updated; failure paths tested; accessibility reviewed; no secrets in commits; unresolved risks documented. Stop when partner contracts or platform permissions are missing rather than inventing integrations.
