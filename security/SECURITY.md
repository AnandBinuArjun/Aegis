# Security architecture and requirements

**Version:** 0.1 | **Status:** Proposed engineering baseline, not validated for live emergency use.

UK adult institutional pilot first; India expansion requires separate approval. Requirements are normative proposals, not claims of implementation or certification. Direct emergency calling must remain available; never promise rescue.

## Baseline
OIDC with short-lived tokens; passkeys/MFA for privileged users; least privilege; explicit tenant and resource authorisation on every request; deny by default. Use managed KMS keys, TLS, private database networking, encrypted backups and secret manager.
## Access matrix
Member: own incidents and grants. Guardian: active scoped grants only. Operator: assigned incidents within tenant and shift. Supervisor: justified reassignment. Tenant admin: membership/configuration, not default evidence access. Privacy admin: governed rights requests. Break-glass: time-limited, reason required, independently reviewed.
## Secure SDLC
Threat model each feature, SAST/SCA/secret scans, SBOM, signed builds, dependency patching, independent penetration test. Map to OWASP ASVS/MASVS and ISO 27001 controls without claiming certification.
## Monitoring
Alert on cross-tenant denial spikes, unusual evidence access, privilege changes, queue lag and credential abuse. Redact locations, tokens and evidence. Security incident response must coordinate with safety operations before disruptive containment.
## Acceptance
No unresolved critical vulnerabilities; high findings require documented independent risk decision and no unacceptable safety risk. Verify revocation, object authorisation, restore and key rotation.
