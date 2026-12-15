# Implementation master prompt

**Version:** 0.1 | **Status:** Proposed engineering baseline, not validated for live emergency use.

UK adult institutional pilot first; India expansion requires separate approval. Requirements are normative proposals, not claims of implementation or certification. Direct emergency calling must remain available; never promise rescue.

Implement AEGIS HUMAN in incremental, reviewed vertical slices using this handbook as the proposed specification. First inspect repository and report existing functionality, gaps and contradictions. Do not overwrite existing work blindly.
1. Create scaffold, local synthetic environment, CI and architecture decision records.
2. Implement tenant identity, resource authorisation and audit with negative tests.
3. Implement durable SOS ingestion, idempotency, outbox and state machine; demonstrate failure states.
4. Implement operator console and mock partner adapter; no live dispatch.
5. Implement mobile app and scoped guardian sharing; test real device limitations.
6. Implement evidence upload, digest verification, retention and custody.
7. Add observability, Terraform, restore drills, security testing and traceability.
At each phase report changed files, exact test commands and actual results, unresolved risks and next steps. Never invent partner API credentials, certification, test passes or production readiness. Stop before live deployment pending human approval and operational safety gates.
