# AEGIS HUMAN
## Human Safety Intelligence & Response Network

**Startup concept and strategic blueprint | Version 1.0 | December 2026**

**Status:** Proposed, pre-validation. Working brand only; trademark and domain availability are unverified. UK-first, India-second. All commercial estimates and targets are hypotheses, not established results.

> The security operations centre for human life.

## 1. Executive summary

AEGIS HUMAN is a proposed privacy-first Human Safety Operating System (HSOS) connecting everyday electronic devices, individuals, institutions and professional response providers. It applies cybersecurity disciplines—authenticated event ingestion, incident triage, response playbooks, evidence preservation and post-incident review—to physical and digital personal safety.

The initial focus is women's safety, with inclusive access for all adults. The company will not replace emergency services, guarantee rescue or claim universal device compatibility. Its initial commercial product will be institutional safety software integrated with existing trained responders, rather than a proprietary 24/7 control room or custom hardware business.

**Investment thesis:** Build the trusted response infrastructure behind safety applications, rather than compete solely on panic buttons. Proceed only after demonstrating buyer demand, operational feasibility and acceptable safety risk.

## 2. Problem and opportunity

- Personal safety tools can fragment alerts, location sharing, incident records and response ownership.
- Users may be unable to unlock a phone, speak safely or maintain connectivity during distress.
- Institutions need accountable incident handling, escalation and service visibility.
- Technology-enabled abuse, stalking and physical threats can overlap.
- Location sharing itself can enable abuse when consent and access controls fail.

The opportunity is to connect these workflows through a reliable, consent-first platform. The existence of these problems does not establish willingness to pay.

## 3. Market and competitive positioning

| Existing alternative | Relevant capability | Strategic implication |
|---|---|---|
| Hollie Guard | Personal alerts, evidence and monitoring offerings | SOS and covert activation are not novel |
| SafeZone | Campus safety and security coordination | Universities already have established alternatives |
| Peoplesafe | Professional monitoring and lone-worker protection | Partner or differentiate on workflow and integration |
| bSafe | Personal safety and contact alerts | Consumer feature competition is crowded |
| Apple Emergency SOS | Native emergency functionality | Complement rather than intercept or replace it |
| Life360 | Family location and safety features | Consent and privacy must be substantive differentiators |
| India ERSS / 112 | Public emergency response infrastructure | Do not duplicate public dispatch |

This is a preliminary competitor map, not a verified current feature or pricing audit. Interview buyers about incumbent contracts, switching costs, procurement cycles and unmet needs.

### Proposed differentiation

1. Hardware-independent, authenticated safety event interface.
2. Unified physical and digital safety case management.
3. Configurable, human-supervised response orchestration across organisations.
4. Abuse-resistant location sharing and access governance.
5. Tamper-evident incident records and controlled evidence sharing.
6. Measurable response reliability and institutional integration.

None of these features alone establishes novelty or a defensible moat. Defensibility must come from validated integrations, trusted partnerships, operational quality and customer retention—not harvesting sensitive personal data.

## 4. Vision, mission and principles

**Vision:** Everyday technology becomes a dependable gateway to appropriate human assistance.

**Mission:** Help people and institutions coordinate physical and digital safety incidents while protecting autonomy and privacy.

**Principles:** Women-first, inclusive by design; consent before surveillance; human accountability; emergency routing independent of AI; transparent coverage; accessibility; no advertising or sale of sensitive safety data.

## 5. Product portfolio

| Module | Purpose | Delivery stage |
|---|---|---|
| AEGIS Personal | SOS, trusted contacts, journey sessions, check-ins | MVP |
| AEGIS Connect | Device adapters, event API and integration SDK | Basic MVP; SDK later |
| AEGIS Command | Incident queue, triage, operator acknowledgement, escalation | MVP |
| AEGIS Evidence | Encrypted records, integrity checks, controlled export | Limited MVP |
| AEGIS Enterprise | Tenant administration, institutional workflows, aggregate reporting | Pilot |
| AEGIS Cyber | Technology-enabled abuse guidance, reporting and specialist referrals | Later |
| AEGIS Safe Network | Participating venues with trained staff and defined assistance | Later |

These are logical modules, not seven separate products to build immediately.

## 6. Users and customers

Primary users: adult students, women travelling alone, lone workers and people experiencing harassment or technology-enabled abuse. Primary buyers: universities, student accommodation providers and employers. Secondary buyers: hospitality venues, transport providers, residential communities and device manufacturers.

Start with one UK institution that has a named security team and an unmet workflow need. Do not onboard children until child safeguarding and age-appropriate design requirements have been independently assessed.

## 7. User journeys

### Emergency activation

1. User activates SOS on a supported phone or watch.
2. Device submits an authenticated event with available location, timestamp and accuracy.
3. Platform acknowledges receipt and displays delivery state where safe.
4. Configured responders receive the event; urgent incidents bypass ordinary check-in queues.
5. Trained operator follows a reviewed playbook and contacts emergency services when appropriate.
6. Incident remains open until an authorised resolution or documented handoff.
7. User receives safe follow-up and controlled access to records.

Direct native emergency calling must remain available. Guardian verification must never be a prerequisite for urgent escalation. If delivery fails, clearly communicate failure and available alternatives.

### Safe journey

User initiates a time-limited session, selects trusted recipients and chooses check-in timing. A missed check-in triggers the agreed workflow, not an automatic conclusion that an assault occurred. Sharing expires at session completion unless a justified active incident requires continuation.

### Digital safety incident

User reports suspected tracking, account abuse, impersonation or harassment. Provide safe-device guidance and specialist referrals; preserve user-selected evidence with consent. Do not automatically remove suspected stalkerware or notify a potentially abusive contact, since this could increase danger.

## 8. Response model

| Priority | Example | Proposed handling |
|---|---|---|
| P0 | Active emergency or credible immediate danger | Immediate routing to available trained response; direct emergency option |
| P1 | Credible threat or suspected stalking | Urgent human assessment and safeguarding workflow |
| P2 | Missed check-in | Configured contact and escalation workflow |
| P3 | Digital safety concern without immediate danger | Guidance and specialist referral |
| P4 | Completed safety session | Closure and retention policy |

Priority is not a medical or police determination. AI cannot downgrade, suppress or close credible emergency events. Operators need documented procedures for silent incidents, unavailable contacts, stale location, duplicate events, accidental alerts, coercion, concurrent incidents and partner outages.

### Incident lifecycle

`CREATED → RECEIVED → ROUTED → ACKNOWLEDGED → ASSESSED → ACTIONED/HANDED_OFF → RESOLVED → CLOSED`

Track delivery failures, retries and escalation deadlines separately. Never equate a push notification receipt with human acknowledgement or emergency dispatch. Maintain an auditable state history.

### Human Safety Operations Centre

Initially use existing institutional security teams with explicit coverage and contracted monitoring providers when needed. Do not imply 24/7 coverage without a contract and tested service. A single continuously staffed seat requires 168 hours weekly (4.2 staff at 40 hours before leave, training or absence); concurrency and supervision add costs.

The IRT should consist of trained operators, authorised institutional security, safeguarding specialists and licensed providers where applicable. Exclude untrained community confrontation or vigilante dispatch.

## 9. Device strategy

| Endpoint | Approach | Priority |
|---|---|---|
| iOS / Android | Native capabilities through mobile app | MVP |
| Apple Watch or Wear OS | One supported platform first | MVP/pilot |
| BLE keyfob | Paired companion app | Phase 2 |
| Smart ring | Manufacturer-approved SDK | Phase 2/3 |
| Laptop | Desktop/web integration | Phase 2 |
| Earbuds / smart speakers | Approved vendor interfaces | Phase 3 |
| Venue panic buttons | Authenticated IoT gateway | Phase 2 |
| Vehicles | Automotive partnerships | Phase 4 |

OS restrictions, battery, permissions, pairing and background execution constrain compatibility. Maintain a tested device/OS support matrix. No claim of support for every electronic device.

Covert triggers, duress PINs and voice phrases require survivor-led safety testing. Sensor anomaly detection is experimental and must not be marketed as reliable assault detection. Avoid continuous audio capture by default.

### Connectivity resilience

Primary authenticated internet delivery; retry with idempotency; supported SMS fallback where consented and safe; direct native emergency calling when available. Bluetooth relay is later research, requiring compatible nearby devices, encrypted payloads, replay protection, expiry and eventual network access. It cannot guarantee offline rescue.

## 10. Technical architecture

```mermaid
flowchart TD
 A[Phone / Watch / Approved device] --> B[Authenticated event gateway]
 B --> C[Durable event queue]
 C --> D[Incident service and deterministic routing]
 D --> E[Operator dashboard / monitoring partner]
 D --> F[Authorised guardian notifications]
 E --> G[Institutional security / emergency services]
 D --> H[Encrypted evidence and audit storage]
 I[AI assistance - optional] -. summaries only .-> E
```

Use a modular monolith initially, with a durable event pipeline and separate workers. Split services only when measured scale or isolation requirements justify it.

| Layer | Proposed stack |
|---|---|
| Mobile | React Native with Swift/Kotlin native modules |
| Wearables | SwiftUI/watchOS or Kotlin/Wear OS |
| Dashboard | Next.js, TypeScript |
| Backend | FastAPI (proposed default) |
| Database | PostgreSQL, PostGIS |
| Events | AWS SQS / EventBridge |
| Workflows | Durable state machine; Temporal if justified |
| Realtime | WebSockets |
| Notifications | APNs, FCM, contracted SMS provider |
| Evidence | S3, KMS, controlled retention |
| Identity | OIDC, passkeys, MFA |
| Infrastructure | AWS UK region, Terraform |
| Observability | OpenTelemetry, Grafana, centralised security logs |
| CI/CD | GitHub Actions |

### Proposed event contract

```json
{
  "schema_version": "1.0",
  "event_id": "uuid",
  "device_id": "registered-device-id",
  "event_type": "SOS",
  "occurred_at": "2026-12-15T13:00:00Z",
  "location": {"latitude": 0, "longitude": 0, "accuracy_m": 50},
  "location_status": "available",
  "communication_preference": "silent",
  "idempotency_key": "unique-event-key"
}
```

Illustrative schema only; coordinates are placeholders. Identity and tenant scope must be derived from authenticated credentials, not trusted from arbitrary client fields. Validate freshness, signatures where appropriate, replay protection and schema version. Allow emergency events without location.

### Proposed API surface

| Method | Path | Purpose |
|---|---|---|
| POST | /v1/events | Submit authenticated safety event |
| GET | /v1/events/{id}/status | Delivery state |
| POST | /v1/sessions | Start safety session |
| POST | /v1/sessions/{id}/check-ins | Record check-in |
| POST | /v1/incidents/{id}/acknowledgements | Authorised operator acknowledgement |
| POST | /v1/incidents/{id}/actions | Record response action |
| POST | /v1/incidents/{id}/evidence | Authorised evidence upload |
| DELETE | /v1/shares/{id} | Revoke sharing |

### Core data entities

Users, devices, organisations, memberships, consent grants, guardians, safety sessions, events, incidents, response actions, delivery attempts, evidence objects, custody records, audit events and retention policies. Enforce tenant isolation and object-level authorisation on every access path.

## 11. Security, privacy and abuse resistance

| Risk | Required control |
|---|---|
| Abusive guardian or partner | Granular consent, expiry, revocation, safe recovery |
| Account compromise | Passkeys/MFA, session controls, risk-aware recovery |
| Malicious operator | Least privilege, access audit, restricted exports, review |
| Forged or replayed SOS | Device authentication, idempotency, replay protection |
| Cross-tenant exposure | Tenant-scoped authorisation and isolation tests |
| Location leakage | Minimise collection, encrypt, restrict retention and access |
| Denial of service | Redundancy, queues, tested failover and abuse controls that preserve emergency access |
| Evidence tampering | Hashes, provenance, tamper-evident custody logs |
| Unsafe notification | User-selected communication preferences and specialist-reviewed content |
| AI error | Deterministic routing, human oversight, no autonomous emergency suppression |

Use OWASP MASVS/ASVS and ISO 27001 as engineering references, not certification claims. Conduct abuse-case threat modelling with safeguarding specialists, independent penetration testing, dependency scanning, secrets management and incident response exercises.

### Evidence governance

Capture only authorised evidence. Record source, acquisition time, integrity hash, access and export history. Use encryption and retention schedules with justified legal holds. Preserve originals and distinguish derived files. Hashing does not establish truth or guarantee court admissibility. Obtain jurisdiction-specific advice on recording and disclosure.

### AI governance

Permitted: summarisation, translation, duplicate suggestions and operator decision support. Prohibited: autonomous denial of assistance, victim credibility scoring, unvalidated assault detection, or emergency routing dependent on model availability. Avoid sending sensitive incident data to external AI services without an appropriate legal and security assessment.

## 12. Reliability and safety assurance

Proposed engineering targets for controlled tests, not contractual guarantees: 99.9% backend availability during pilot coverage, p95 gateway acknowledgement within 2 seconds on supported healthy networks, zero silent loss of accepted test events, and 100% execution of tested critical escalation paths. Operator response targets must be agreed with the actual partner. Track end-to-end delivery separately from backend availability.

Test weak connectivity, expired credentials, battery restrictions, permission revocation, duplicate and out-of-order events, notification outages, stale GPS, device loss, partner downtime, disaster recovery, accessibility and simultaneous emergencies. Define recovery objectives through a business impact assessment and test them before launch.

Maintain a safety case, hazard register, incident review process, rollback plan and release gates. A real-user pilot requires independent safeguarding and security sign-off, documented coverage and clear emergency alternatives.

## 13. UK and India regulatory workstreams

### United Kingdom

Assess UK GDPR and Data Protection Act 2018 obligations, lawful bases, special-category processing where applicable, DPIA, processor contracts, retention, international transfers, breach handling and user rights. Location is personal data; audio and incident records may reveal special-category information. Assess applicable monitoring and lone-worker standards, including BS 8484 and BS 9518, with a qualified partner; verify current editions and applicability. Review SIA licensing where relevant, police escalation arrangements, insurance, consumer protection and accessibility. Emergency numbers: 999/112.

### India

Assess the Digital Personal Data Protection Act 2023 and applicable phased rules, local processing and transfer requirements, consent, notices, grievance handling, security safeguards and breach obligations. Work with local institutions and ERSS/112 stakeholders; do not assume public dispatch API access. Validate local language support, regional operational differences and insurance. Consider Kerala as a pilot only if local partnerships justify it.

This is a compliance planning checklist, not legal advice or a current regulatory certification. Obtain qualified advice in each jurisdiction before deployment.

## 14. Business model

Institutional-first B2B2C: organisations fund access for covered users. Maintain free core safety functions and avoid disabling essential emergency access due to missed payments.

| Offering | Indicative pricing hypothesis |
|---|---|
| Personal Free | £0 |
| Personal Plus | £4.99/month |
| Professional monitoring | £9.99–19.99/month, subject to partner costs |
| Enterprise | £2–6/covered user/month |
| API / white label | Negotiated, later stage |

Test minimum contract fees, per-active-user versus per-covered-user pricing, onboarding costs, monitoring usage charges and renewal terms. Never sell location data or charge for a safety badge without meaningful verification.

### Illustrative revenue scenario

10 institutions × 500 covered users × £3/month = £15,000 MRR. 1,000 consumer subscribers × £4.99 = £4,990 MRR. Combined £19,990 MRR / £239,880 annualised revenue. At assumed £15,000 monthly operating cost, illustrative surplus is £4,990 before tax and omitted expenses. This is arithmetic, not a forecast; it assumes full billing, no churn, discounts, VAT or collection losses.

Track gross margin after monitoring and communications, acquisition cost, sales cycle, renewal, active usage and cost per incident. Estimate TAM/SAM/SOM bottom-up using verified institution counts and reachable contract values; no unsupported market-size figure is asserted.

## 15. Go-to-market and growth

Start with one institutional pilot, then obtain references and expand to similar buyers. Use guardian invitations with consent, time-limited walk-home links, safety education, institutional onboarding and approved venue QR codes. Build relationships with women's safety organisations and safeguarding experts without implying endorsements.

AEGIS Safe Network should require staff training, documented coverage, periodic review and complaints handling. A badge is not a guarantee of safety. Later pursue hardware SDK distribution and white-label licensing.

## 16. Indicative investment

| Category | Low | High |
|---|---:|---:|
| Product engineering | £15,000 | £35,000 |
| Legal, privacy, safeguarding | £5,000 | £12,000 |
| Independent security testing | £4,000 | £10,000 |
| Cloud and communications | £2,000 | £5,000 |
| Monitoring integration and pilot | £5,000 | £15,000 |
| Insurance and contingency | £5,000 | £12,000 |
| Research and market development | £3,000 | £8,000 |
| **Total** | **£39,000** | **£97,000** |

Planning envelope only, assuming substantial founder labour and limited integrations. Excludes a proprietary control room and full rollout. Obtain supplier quotes, include founder compensation, tax, ongoing support and runway in a proper cash-flow model. Do not commit this budget before validation.

## 17. MVP scope and roadmap

**In scope:** phone SOS, guardian circle, active-incident location, safety timer, operator dashboard, escalation playbooks, basic evidence vault, delivery acknowledgement/failure handling, one institutional response integration and one watch platform if feasible.

**Out of scope:** custom hardware, universal device support, automatic assault detection, Bluetooth mesh, vehicle integration, untrained community dispatch, own 24/7 centre and simultaneous international launch.

| Phase | Indicative timing | Exit gate |
|---|---|---|
| Discovery | Month 1 | Buyer interviews, safeguarding review, credible pilot interest |
| Prototype | Months 2–3 | Simulated SOS-to-dashboard and failure handling demonstrated |
| Pilot preparation | Months 4–5 | Partner agreement, DPIA, security and safety tests |
| Controlled UK pilot | Month 6 | Defined coverage, trained responders, measured exercises |
| UK expansion | Months 7–12 | Paid renewals, acceptable unit economics and safety performance |
| India pilot | Months 12–18 | Local compliance, language and response partnerships |
| Platform expansion | Months 18–24+ | Proven demand for SDK, white label and new devices |

Timelines are conditional; release gates override dates.

## 18. Founding team and governance

CEO: commercial strategy, funding and partnerships. CTO: architecture, engineering, cybersecurity and reliability. COO: monitoring operations, partner SLAs and operational continuity. Safeguarding lead: survivor-informed policies and response safety. Legal/privacy advisers: regulatory assessment, liability and contracts.

Anand Binu Arjun is a proposed CTO/co-founder candidate, subject to agreement. Responsibilities should not include sole ownership of physical emergency operations or legal safeguarding. Agree equity, vesting, compensation, IP assignment, decision rights, expenses, liability, working hours and exit provisions before production development. Separate startup IP from existing employer and personal projects. Confirm employment and immigration/work authorisation implications with qualified advisers where applicable.

## 19. Risk register

| Risk | Mitigation / decision gate |
|---|---|
| No paying buyers | Stop or pivot after discovery; require budget-backed pilot |
| Existing competitors satisfy demand | Target a verified integration or workflow gap |
| Missed emergency | Tested delivery, fallback, coverage disclosure and safety case |
| Excessive false alerts | Human-reviewed workflows and measured incident economics |
| Stalking enabled by platform | Survivor-led abuse testing and consent controls |
| Monitoring partner unavailable | Do not launch monitored service without contract |
| Liability or insurance gap | Obtain legal review and adequate coverage |
| Device API restrictions | Supported-device matrix and narrow MVP |
| Sensitive data breach | Minimise, isolate, encrypt, audit and test |
| International complexity | UK first, local India pilot later |
| Founder conflict | Written agreements before code and spending |

## 20. First 30 days and go/no-go decision

- Days 1–7: agree founder roles; interview safeguarding specialists; map incumbent alternatives and buyer pain.
- Days 8–14: interview users and institutional buyers; speak with monitoring providers; draft threat model and cost assumptions.
- Days 15–21: build a non-production demonstration with simulated incidents; test failure states; validate integration options.
- Days 22–30: seek written pilot commitments and budget; review legal, safeguarding and operational blockers; decide whether to proceed.

Targets: 30–50 user interviews, 10–15 buyer interviews, 3–5 monitoring provider discussions, at least 3 safeguarding specialist consultations, 2 written pilot expressions of interest and one demonstration. These are proposed targets, not completed activities. Use trauma-informed research and avoid collecting unnecessary survivor details.

**Go:** credible budget-backed institutional demand, feasible response partnership, acceptable preliminary safety assessment and agreed founder terms. **Hold:** unresolved compliance, insurance, integration or operational risks. **Pivot:** buyers value case management or digital safety but not monitored SOS. **No-go:** no viable paying segment or inability to provide a safe response service.

## 21. Documentation roadmap

```text
01-business/ BUSINESS_PLAN.md MARKET_RESEARCH.md COMPETITOR_ANALYSIS.md BUSINESS_MODEL.md GO_TO_MARKET.md FINANCIAL_PROJECTIONS.md INVESTOR_PITCH.md
02-product/ PRD.md MVP_SCOPE.md USER_JOURNEYS.md PRODUCT_ROADMAP.md DESIGN_SYSTEM.md ACCESSIBILITY.md
03-engineering/ AGENTS.md ARCHITECTURE.md API_CONTRACTS.md DATABASE_SCHEMA.md DEVICE_INTEGRATION_SDK.md EVENT_PROTOCOL.md DEPLOYMENT.md TESTING.md
04-security/ SECURITY.md THREAT_MODEL.md ABUSE_CASES.md PRIVACY_ARCHITECTURE.md CHAIN_OF_CUSTODY.md AI_GOVERNANCE.md DISASTER_RECOVERY.md
05-safety-operations/ RESPONSE_PLAYBOOKS.md INCIDENT_CLASSIFICATION.md SAFEGUARDING_POLICY.md MONITORING_CENTRE_SOP.md FALSE_ALERT_MANAGEMENT.md EMERGENCY_ESCALATION.md OPERATIONAL_SAFETY_CASE.md
06-compliance/ UK_COMPLIANCE.md INDIA_COMPLIANCE.md DPIA.md DATA_RETENTION.md RISK_REGISTER.md INSURANCE_REQUIREMENTS.md
07-company/ FOUNDERS_AGREEMENT.md EQUITY_STRUCTURE.md IP_OWNERSHIP.md HIRING_PLAN.md PARTNERSHIP_STRATEGY.md
```

These are future deliverables, not separate files included in this concept document.

## 22. Investor pitch

AEGIS HUMAN is building privacy-first human safety infrastructure that transforms supported everyday devices into connected safety endpoints. By combining cybersecurity, accountable incident management, secure evidence preservation and professional response coordination, we aim to help individuals and institutions address physical and digital threats through one unified platform. Women-first, inclusive by design and built for responsible international expansion.

## 23. Reference points for due diligence

- UK Information Commissioner's Office: https://ico.org.uk/
- UK Security Industry Authority: https://www.gov.uk/government/organisations/security-industry-authority
- British Standards Institution: https://www.bsigroup.com/
- India Emergency Response Support System: https://112.gov.in/
- India Ministry of Electronics and Information Technology: https://www.meity.gov.in/
- OWASP Mobile Application Security: https://mas.owasp.org/
- OWASP Application Security Verification Standard: https://owasp.org/www-project-application-security-verification-standard/

These are starting points for verification, not evidence of completed legal or market research. Current requirements, competitor features and partner availability have not been independently verified for this document.

## 24. Final recommendation

Proceed with discovery and a narrow demonstration, not a full commercial build. The most promising proposition is a trusted institutional response platform connecting supported devices, trained responders and privacy-preserving incident workflows. The largest unresolved risks are willingness to pay, safeguarding, monitoring economics, reliable delivery and liability. Validate those before expanding into hardware, AI detection, offline mesh or a second country.
