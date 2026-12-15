"""Synthetic seed data for local development and testing ONLY.

NEVER use real victim data or production credentials in this script.
"""

from __future__ import annotations

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import Base, get_engine, get_session_factory
from app.core.security import Role, hash_password
from app.models import Device, Organisation, OrganisationMembership, User
from app.orchestration import seed_default_playbooks

DEMO_PASSWORD = "AegisSandbox!Password2026"


async def seed_synthetic_data(session: AsyncSession) -> dict:
    await seed_default_playbooks(session)

    orgs_spec = [
        {
            "name": "Demo University UK (Synthetic)",
            "slug": "demo-university-uk",
            "org_type": "UNIVERSITY",
            "country_code": "GB",
            "region": "eu-west-2",
        },
        {
            "name": "Partner Campus B (Synthetic)",
            "slug": "partner-campus-b",
            "org_type": "UNIVERSITY",
            "country_code": "GB",
            "region": "eu-west-2",
        },
    ]

    orgs: dict[str, Organisation] = {}
    for spec in orgs_spec:
        org = (
            await session.execute(select(Organisation).where(Organisation.slug == spec["slug"]))
        ).scalar_one_or_none()
        if org is None:
            org = Organisation(**spec)
            session.add(org)
            await session.flush()
        orgs[spec["slug"]] = org

    users_spec = [
        ("alice.member@synthetic.example.org", "Alice Synthetic (Member)", "demo-university-uk", Role.PERSONAL_USER),
        ("maya.guardian@synthetic.example.org", "Maya Synthetic (Guardian)", "demo-university-uk", Role.GUARDIAN),
        ("sam.operator@synthetic.example.org", "Sam Synthetic (Operator)", "demo-university-uk", Role.SAFETY_OPERATOR),
        ("claire.supervisor@synthetic.example.org", "Claire Synthetic (Supervisor)", "demo-university-uk", Role.INCIDENT_SUPERVISOR),
        ("dev.reviewer@synthetic.example.org", "Dev Synthetic (Evidence Reviewer)", "demo-university-uk", Role.EVIDENCE_REVIEWER),
        ("nina.admin@synthetic.example.org", "Nina Synthetic (Org Admin)", "demo-university-uk", Role.ORGANISATION_ADMIN),
        ("auditor@synthetic.example.org", "Alex Synthetic (Compliance Auditor)", "demo-university-uk", Role.COMPLIANCE_AUDITOR),
        ("bob.other@synthetic.example.org", "Bob Synthetic (Tenant B Member)", "partner-campus-b", Role.PERSONAL_USER),
        ("op.other@synthetic.example.org", "Jordan Synthetic (Tenant B Operator)", "partner-campus-b", Role.SAFETY_OPERATOR),
    ]

    created_users: dict[str, User] = {}
    for email, name, org_slug, role in users_spec:
        user = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if user is None:
            user = User(
                email=email,
                full_name=name,
                password_hash=hash_password(DEMO_PASSWORD),
                status="ACTIVE",
            )
            session.add(user)
            await session.flush()
        created_users[email] = user

        org = orgs[org_slug]
        mem = (
            await session.execute(
                select(OrganisationMembership).where(
                    OrganisationMembership.tenant_id == org.id,
                    OrganisationMembership.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if mem is None:
            session.add(
                OrganisationMembership(
                    tenant_id=org.id,
                    user_id=user.id,
                    role=role.value,
                    status="ACTIVE",
                )
            )

    alice = created_users["alice.member@synthetic.example.org"]
    demo_org = orgs["demo-university-uk"]
    dev = (
        await session.execute(
            select(Device).where(Device.user_id == alice.id, Device.device_name == "Alice Simulator Phone")
        )
    ).scalar_one_or_none()
    if dev is None:
        session.add(
            Device(
                tenant_id=demo_org.id,
                user_id=alice.id,
                device_name="Alice Simulator Phone",
                device_type="SIMULATOR",
                integration_tier="SIMULATED",
                capabilities_json={"sos_button": True, "silent_sos": True, "location_optional": True},
            )
        )

    await session.commit()
    return {
        "organisations": [o.slug for o in orgs.values()],
        "synthetic_users": list(created_users.keys()),
    }


async def main() -> None:
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = get_session_factory(engine)
    async with factory() as session:
        result = await seed_synthetic_data(session)
        print("Seeded synthetic data:", result)


if __name__ == "__main__":
    asyncio.run(main())
