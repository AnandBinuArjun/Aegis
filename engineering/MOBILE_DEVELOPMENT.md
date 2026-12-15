# Mobile development specification

**Version:** 0.1 | **Status:** Proposed engineering baseline, not validated for live emergency use.

UK adult institutional pilot first; India expansion requires separate approval. Requirements are normative proposals, not claims of implementation or certification. Direct emergency calling must remain available; never promise rescue.

## Modules
Enrollment, SOS, local event queue, journey timer, consent, evidence, settings, coverage and accessibility. Store minimal pending events encrypted with OS-protected keys. Avoid storing long-term location history.
## State handling
Local pending → transmitted → server receipt → operator acknowledgement. Retry with bounded backoff and same event ID; show explicit uncertainty. Native emergency calling is separate and never waits for backend.
## Platform constraints
Validate background execution, permissions, watch pairing and notification delivery on supported real devices. No hidden microphone or continuous tracking by default. Test locked screen and revoked permissions; document unsupported cases.
## Acceptance
Real-device tests across declared OS versions, battery saver, airplane mode, low storage, app restart and network switching; no false success UI.
