# AEGIS HUMAN engineering handbook

**Version:** 0.1 | **Status:** Proposed engineering baseline, not validated for live emergency use.

UK adult institutional pilot first; India expansion requires separate approval. Requirements are normative proposals, not claims of implementation or certification. Direct emergency calling must remain available; never promise rescue.

## Purpose
Build a consent-first personal safety event and response platform. Begin with a modular backend, mobile SOS, institutional operator console and a contracted response workflow. All exercises use synthetic identities and explicitly marked test incidents.
## Reading order
Product requirements → architecture → API and data contracts → security and safeguarding → response playbooks → testing → deployment and release gates.
## Ownership
CTO owns engineering; safety lead owns hazard acceptance; privacy lead owns data governance; operations lead owns response coverage. No single owner may approve all release gates.
## Status
Proposed engineering baseline with a **functional local sandbox backend** (`backend/`), **ASEP v1.0 JSON schema** (`packages/event-contracts/`), **Ed25519 device simulator** (`integrations/simulators/`), **AEGIS Command sandbox dashboard** (`apps/command-dashboard/`), **public website** (`apps/website/`), **mobile source scaffold** (`apps/personal-mobile/`), **CI workflow** (`.github/workflows/ci.yml`), and **AWS London Terraform template** (`infrastructure/terraform/`). No partner contract, independent certification, physical-device lab validation, or live production readiness is asserted. See [RELEASE_READINESS.md](RELEASE_READINESS.md) and [docs/LOCAL_DEVELOPMENT.md](docs/LOCAL_DEVELOPMENT.md).

## Document index
- [AGENTS](AGENTS.md)
- [API_CONTRACTS](engineering/API_CONTRACTS.md)
- [ARCHITECTURE](engineering/ARCHITECTURE.md)
- [DATABASE_SCHEMA](engineering/DATABASE_SCHEMA.md)
- [DEPLOYMENT](engineering/DEPLOYMENT.md)
- [DEVICE_INTEGRATION_SDK](engineering/DEVICE_INTEGRATION_SDK.md)
- [IMPLEMENTATION_PROMPT](engineering/IMPLEMENTATION_PROMPT.md)
- [MOBILE_DEVELOPMENT](engineering/MOBILE_DEVELOPMENT.md)
- [REPOSITORY_SCAFFOLD](engineering/REPOSITORY_SCAFFOLD.md)
- [TESTING](engineering/TESTING.md)
- [DISASTER_RECOVERY](operations/DISASTER_RECOVERY.md)
- [OPERATIONAL_SAFETY_CASE](operations/OPERATIONAL_SAFETY_CASE.md)
- [RESPONSE_PLAYBOOKS](operations/RESPONSE_PLAYBOOKS.md)
- [DESIGN_SYSTEM](product/DESIGN_SYSTEM.md)
- [MVP_SCOPE](product/MVP_SCOPE.md)
- [PRD](product/PRD.md)
- [USER_JOURNEYS](product/USER_JOURNEYS.md)
- [AI_GOVERNANCE](security/AI_GOVERNANCE.md)
- [CHAIN_OF_CUSTODY](security/CHAIN_OF_CUSTODY.md)
- [COMPLIANCE](security/COMPLIANCE.md)
- [PRIVACY_DPIA](security/PRIVACY_DPIA.md)
- [SECURITY](security/SECURITY.md)
- [SECURITY_INCIDENT_RESPONSE](security/SECURITY_INCIDENT_RESPONSE.md)
- [THREAT_MODEL](security/THREAT_MODEL.md)
