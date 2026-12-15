# WebSocket Security Report

**Date:** 2026-12-15 | **Status:** **PASSED** (automated verification in `test_phase13_security.py`).

| Control | Implementation | Test Result |
|---|---|---|
| Pre-accept auth (no anonymous WS) | Single-use 30s ticket via `POST /api/v1/auth/ws-ticket` | `PASSED` (`code 1008`) |
| No bearer JWT in URL query string | Opaque CSPRNG ticket (`secrets.token_urlsafe(32)`) | `PASSED` |
| Role enforcement | `OPERATOR_ROLES` required for ticket & WS connect | `PASSED` (`403` for personal user) |
| Cross-tenant subscription blocked | `ticket.tenant_id == path tenant_id` verified before `accept()` | `PASSED` (`code 1008`) |
| Ticket replay blocked | Atomic `.pop()` on consume | `PASSED` (`code 1008`) |
| Origin allowlist | Strict match against `CORS_ALLOWED_ORIGINS` (blocks `null` too) | `PASSED` (`code 1008`) |
| Session revocation disconnect | `ws_hub.revoke_session()` called on logout & refresh reuse | `IMPLEMENTED` |
| Broadcast payload minimisation | Allowlist strips `latitude`, `longitude`, `email`, PII | `PASSED` |
| Heartbeat & message-size cap | `ping`→`pong`, `MAX_WS_MESSAGE_BYTES=1024` | `PASSED` |
