# Device integration and event protocol

**Version:** 0.1 | **Status:** Proposed engineering baseline, not validated for live emergency use.

UK adult institutional pilot first; India expansion requires separate approval. Requirements are normative proposals, not claims of implementation or certification. Direct emergency calling must remain available; never promise rescue.

## Adapter contract
Adapter provides capabilities(), enroll(), submitEvent(), receiptStatus(), revoke(). Capabilities explicitly declare supported trigger, connectivity and background restrictions. Do not claim system-wide button interception.
## Event envelope
Version, event UUID, enrolled device ID, event type, device timestamp, optional location and accuracy, signature where supported. Server assigns receipt time. Device clock is untrusted; stale SOS is flagged for review rather than silently dropped.
## Security
Per-device credentials, secure key storage, revocation, nonce/replay protection and TLS. Never embed shared production secrets in firmware. Test duplicate delivery, pairing loss, battery exhaustion, permission denial and watch-phone disconnection.
## Compatibility
Maintain tested OS/device matrix. BLE and mesh are research-only until measured; no offline delivery guarantee. Partner adapters require conformance tests and signed integration agreement.
