# Design system and accessibility

**Version:** 0.1 | **Status:** Proposed engineering baseline, not validated for live emergency use.

UK adult institutional pilot first; India expansion requires separate approval. Requirements are normative proposals, not claims of implementation or certification. Direct emergency calling must remain available; never promise rescue.

## Visual system
Proposed light-first interface with optional dark mode. Navy #142C46, white #FFFFFF, blue #245DA8, critical #B42318. Verify actual contrast for every state against WCAG 2.2 AA targets.
## Components
SOS action, delivery status, coverage banner, incident timeline, consent sheet, evidence uploader, operator queue, handoff confirmation.
## Interaction
Use text plus icon for state; do not rely on red/green. Critical controls have generous touch targets and screen-reader labels. Avoid mandatory confirmation that delays explicit SOS; cancellation creates an audited event rather than deleting an alert.
## Acceptance
Keyboard-only console, 200% zoom, dynamic type, reduced motion, screen-reader test on real devices, usability exercises with safeguarding review.
