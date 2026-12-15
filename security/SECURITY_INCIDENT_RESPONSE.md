# Cybersecurity incident response

**Version:** 0.1 | **Status:** Proposed engineering baseline, not validated for live emergency use.

UK adult institutional pilot first; India expansion requires separate approval. Requirements are normative proposals, not claims of implementation or certification. Direct emergency calling must remain available; never promise rescue.

## Classification
Critical: location/evidence exposure, compromised operator, emergency pipeline integrity or availability loss. High: credible privilege abuse or partner credential compromise. Assign security incident commander and safety liaison.
## Process
Detect and preserve logs → assess affected people and active incidents → contain with safety-aware fallback → eradicate → restore and reconcile → notify affected parties/regulators where required → post-incident review. UK reportable personal data breaches generally require ICO notification within 72 hours of awareness; counsel determines applicability and India obligations.
## Playbooks
Compromised guardian: revoke sessions and grants, safe-channel contact. Insider: suspend scoped access, preserve audit, reassign incidents. Credential leak: rotate keys, verify callbacks. Availability attack: protect ingestion, activate manual fallback. Do not send sensitive notifications to unsafe channels.
## Evidence
Timeline, decisions, impact, custody, notification rationale and corrective actions. Conduct tabletop before pilot.
