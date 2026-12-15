"""Identity and Access Management: registration, login, rotating refresh tokens, MFA."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit
from app.core.database import get_db, set_tenant_context
from app.core.security import (
    OPERATOR_ROLES,
    Principal,
    Role,
    create_access_token,
    create_refresh_token,
    generate_totp_secret,
    get_current_principal,
    hash_opaque_token,
    hash_password,
    require_roles,
    verify_password,
    verify_totp,
)
from app.incidents.ws_security import get_ws_ticket_store, ws_hub
from app.models import AuthSession, Organisation, OrganisationMembership, User

router = APIRouter(prefix="/auth", tags=["Identity & Auth"])


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    full_name: str = Field(min_length=2, max_length=200)
    organisation_slug: str = Field(default="demo-university-uk", max_length=100)
    preferred_locale: str = Field(default="en-GB", max_length=16)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    organisation_slug: str | None = None
    totp_code: str | None = None


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=20)


class MfaVerifyRequest(BaseModel):
    code: str = Field(min_length=6, max_length=6)


class BreakGlassRequest(BaseModel):
    reason: str = Field(min_length=15, max_length=500)
    target_resource_id: str = Field(min_length=4, max_length=64)


def _ensure_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)):
    existing = (
        await db.execute(select(User).where(User.email == payload.email.lower()))
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    org = (
        await db.execute(
            select(Organisation).where(Organisation.slug == payload.organisation_slug)
        )
    ).scalar_one_or_none()
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organisation not found",
        )

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        preferred_locale=payload.preferred_locale,
        status="ACTIVE",
    )
    db.add(user)
    await db.flush()

    membership = OrganisationMembership(
        tenant_id=org.id,
        user_id=user.id,
        role=Role.PERSONAL_USER.value,
        status="ACTIVE",
    )
    db.add(membership)
    await db.flush()

    await record_audit(
        db,
        tenant_id=org.id,
        actor_id=user.id,
        actor_role=Role.PERSONAL_USER.value,
        action="USER_REGISTERED",
        resource_type="USER",
        resource_id=user.id,
    )
    await db.commit()
    return {
        "user_id": user.id,
        "email": user.email,
        "tenant_id": org.id,
        "role": Role.PERSONAL_USER.value,
        "status": "ACTIVE",
    }


@router.post("/login")
async def login(payload: LoginRequest, request: Request, db: AsyncSession = Depends(get_db)):
    user = (
        await db.execute(select(User).where(User.email == payload.email.lower()))
    ).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if user.status != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive",
        )

    is_postgres = db.get_bind().dialect.name == "postgresql"
    if is_postgres:
        row = (
            await db.execute(
                text(
                    "SELECT tenant_id, role, org_name, org_slug "
                    "FROM aegis_lookup_login_membership(:uid, :slug)"
                ),
                {"uid": user.id, "slug": payload.organisation_slug},
            )
        ).first()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No active organisation membership found",
            )
        org_id, member_role, org_name, org_slug = row
        await set_tenant_context(db, org_id)
        org = (await db.execute(select(Organisation).where(Organisation.id == org_id))).scalar_one()
        membership_role = member_role
    else:
        stmt = (
            select(OrganisationMembership, Organisation)
            .join(Organisation, Organisation.id == OrganisationMembership.tenant_id)
            .where(
                OrganisationMembership.user_id == user.id,
                OrganisationMembership.status == "ACTIVE",
            )
        )
        if payload.organisation_slug:
            stmt = stmt.where(Organisation.slug == payload.organisation_slug)
        row = (await db.execute(stmt)).first()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No active organisation membership found",
            )
        membership, org = row
        membership_role = membership.role

    mfa_verified = False
    if user.mfa_enabled:
        if not payload.totp_code or not verify_totp(user.mfa_secret_b32 or "", payload.totp_code):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Valid MFA TOTP code required",
            )
        mfa_verified = True

    raw_refresh, refresh_hash, refresh_exp = create_refresh_token()
    auth_sess = AuthSession(
        user_id=user.id,
        tenant_id=org.id,
        refresh_token_hash=refresh_hash,
        user_agent=(request.headers.get("user-agent") or "")[:250],
        mfa_verified=mfa_verified,
        expires_at=refresh_exp,
    )
    db.add(auth_sess)
    await db.flush()

    access_token, access_exp = create_access_token(
        subject=user.id,
        tenant_id=org.id,
        role=membership_role,
        session_id=auth_sess.id,
        mfa_verified=mfa_verified,
    )

    await record_audit(
        db,
        tenant_id=org.id,
        actor_id=user.id,
        actor_role=membership_role,
        action="USER_LOGIN",
        resource_type="SESSION",
        resource_id=auth_sess.id,
        metadata={"mfa_verified": mfa_verified},
    )
    await db.commit()

    return {
        "access_token": access_token,
        "refresh_token": raw_refresh,
        "token_type": "bearer",
        "expires_at": access_exp.isoformat(),
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "tenant_id": org.id,
            "organisation_name": org.name,
            "organisation_slug": org.slug,
            "role": membership_role,
            "mfa_enabled": user.mfa_enabled,
        },
    }


@router.post("/refresh")
async def refresh_tokens(payload: RefreshRequest, db: AsyncSession = Depends(get_db)):
    token_hash = hash_opaque_token(payload.refresh_token)
    if db.get_bind().dialect.name == "postgresql":
        tid = (
            await db.execute(
                text("SELECT aegis_lookup_session_tenant(:h)"), {"h": token_hash}
            )
        ).scalar_one_or_none()
        if tid:
            await set_tenant_context(db, tid)
    auth_sess = (
        await db.execute(
            select(AuthSession).where(AuthSession.refresh_token_hash == token_hash)
        )
    ).scalar_one_or_none()
    if auth_sess is None:
        # Check for refresh token reuse (theft detection)
        reused = (
            await db.execute(
                select(AuthSession).where(AuthSession.previous_refresh_hash == token_hash)
            )
        ).scalar_one_or_none()
        if reused is not None:
            reused.revoked_at = datetime.now(timezone.utc)
            reused.revoke_reason = "REFRESH_TOKEN_REUSE_DETECTED"
            await ws_hub.revoke_session(reused.id)
            await record_audit(
                db,
                tenant_id=reused.tenant_id,
                actor_id=reused.user_id,
                actor_role="UNKNOWN",
                action="SESSION_REVOKED_TOKEN_REUSE",
                resource_type="SESSION",
                resource_id=reused.id,
                outcome="ALERT",
            )
            await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )

    now = datetime.now(timezone.utc)
    if auth_sess.revoked_at is not None or _ensure_aware(auth_sess.expires_at) < now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token expired or session revoked",
        )

    membership = (
        await db.execute(
            select(OrganisationMembership).where(
                OrganisationMembership.tenant_id == auth_sess.tenant_id,
                OrganisationMembership.user_id == auth_sess.user_id,
                OrganisationMembership.status == "ACTIVE",
            )
        )
    ).scalar_one_or_none()
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Membership no longer active",
        )

    new_raw, new_hash, new_exp = create_refresh_token()
    auth_sess.previous_refresh_hash = auth_sess.refresh_token_hash
    auth_sess.refresh_token_hash = new_hash
    auth_sess.expires_at = new_exp

    access_token, access_exp = create_access_token(
        subject=auth_sess.user_id,
        tenant_id=auth_sess.tenant_id,
        role=membership.role,
        session_id=auth_sess.id,
        mfa_verified=auth_sess.mfa_verified,
    )
    await db.commit()
    return {
        "access_token": access_token,
        "refresh_token": new_raw,
        "token_type": "bearer",
        "expires_at": access_exp.isoformat(),
    }


@router.post("/logout")
async def logout(
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    auth_sess = (
        await db.execute(select(AuthSession).where(AuthSession.id == principal.session_id))
    ).scalar_one_or_none()
    if auth_sess and auth_sess.revoked_at is None:
        auth_sess.revoked_at = datetime.now(timezone.utc)
        auth_sess.revoke_reason = "USER_LOGOUT"
        await ws_hub.revoke_session(auth_sess.id)
        await record_audit(
            db,
            tenant_id=principal.tenant_id,
            actor_id=principal.user_id,
            actor_role=principal.role.value,
            action="USER_LOGOUT",
            resource_type="SESSION",
            resource_id=auth_sess.id,
        )
        await db.commit()
    return {"status": "LOGGED_OUT"}


@router.post("/ws-ticket")
async def issue_websocket_ticket(
    principal: Principal = Depends(require_roles(OPERATOR_ROLES)),
):
    """Issue a short-lived (30s), single-use ticket for /api/v1/ws/command/{tenant_id}.

    Prevents exposing long-lived bearer JWTs in WebSocket URL query strings.
    """
    ticket, ttl = get_ws_ticket_store().issue(
        user_id=principal.user_id,
        tenant_id=principal.tenant_id,
        role=principal.role.value,
        session_id=principal.session_id,
    )
    return {
        "ticket": ticket,
        "expires_in_seconds": ttl,
        "tenant_id": principal.tenant_id,
    }


@router.get("/me")
async def get_me(
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    user = (await db.execute(select(User).where(User.id == principal.user_id))).scalar_one()
    org = (
        await db.execute(select(Organisation).where(Organisation.id == principal.tenant_id))
    ).scalar_one()
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "tenant_id": org.id,
        "organisation_name": org.name,
        "role": principal.role.value,
        "mfa_enabled": user.mfa_enabled,
        "notification_privacy_mode": user.notification_privacy_mode,
        "preferred_locale": user.preferred_locale,
        "accessibility_prefs": user.accessibility_prefs_json,
    }


@router.post("/mfa/setup")
async def setup_mfa(
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    user = (await db.execute(select(User).where(User.id == principal.user_id))).scalar_one()
    secret = generate_totp_secret()
    user.mfa_secret_b32 = secret
    await record_audit(
        db,
        tenant_id=principal.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="MFA_SETUP_INITIATED",
        resource_type="USER",
        resource_id=user.id,
    )
    await db.commit()
    return {
        "secret_b32": secret,
        "otpauth_uri": f"otpauth://totp/AEGIS%20HUMAN:{user.email}?secret={secret}&issuer=AEGIS%20HUMAN",
        "note": "Verify with POST /api/v1/auth/mfa/verify to activate MFA.",
    }


@router.post("/mfa/verify")
async def verify_mfa(
    payload: MfaVerifyRequest,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    user = (await db.execute(select(User).where(User.id == principal.user_id))).scalar_one()
    if not user.mfa_secret_b32 or not verify_totp(user.mfa_secret_b32, payload.code):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid TOTP verification code",
        )
    user.mfa_enabled = True
    await record_audit(
        db,
        tenant_id=principal.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="MFA_ENABLED",
        resource_type="USER",
        resource_id=user.id,
    )
    await db.commit()
    return {"mfa_enabled": True}


@router.post("/break-glass")
async def request_break_glass(
    payload: BreakGlassRequest,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    if principal.role not in {
        Role.INCIDENT_SUPERVISOR,
        Role.SECURITY_ADMIN,
        Role.SAFEGUARDING_SPECIALIST,
    }:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Break-glass requests require Supervisor, Safeguarding, or Security Admin role",
        )
    audit = await record_audit(
        db,
        tenant_id=principal.tenant_id,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        action="BREAK_GLASS_REQUESTED",
        resource_type="INCIDENT_OR_RESOURCE",
        resource_id=payload.target_resource_id,
        outcome="PENDING_REVIEW",
        metadata={"reason": payload.reason},
    )
    await db.commit()
    return {
        "audit_id": audit.id,
        "status": "LOGGED_FOR_INDEPENDENT_REVIEW",
        "warning": "Time-limited emergency access is audited and reviewed by Compliance.",
    }
