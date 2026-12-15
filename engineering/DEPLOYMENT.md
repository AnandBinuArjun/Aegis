# Deployment and release management

**Version:** 0.1 | **Status:** Proposed engineering baseline, not validated for live emergency use.

UK adult institutional pilot first; India expansion requires separate approval. Requirements are normative proposals, not claims of implementation or certification. Direct emergency calling must remain available; never promise rescue.

## Environments
Local synthetic; CI ephemeral; staging isolated partner simulator; pilot production separate account and credentials. Infrastructure via reviewed Terraform; private DB, managed secrets, WAF and encrypted storage.
## Pipeline
Lint/typecheck → tests → SAST/SCA/secrets → SBOM → signed image → staging migration → smoke and failure tests → human release approval → gradual rollout. Use backward-compatible schema changes and feature flags; flags must not disable emergency access silently.
## Rollback
Stop rollout, preserve incident state, revert compatible application version, reconcile queue and notify operators. Destructive migrations require explicit recovery plan. Verify receipt and partner status after rollback.
## Operations
On-call ownership, dashboards, runbooks, backup restore evidence, cost alarms, access review. No production credentials in CI logs. Release requires safety and privacy sign-off in addition to engineering approval.
