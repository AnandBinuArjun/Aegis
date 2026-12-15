"""Security primitives: passwords, JWT, TOTP MFA, RBAC, Ed25519/HMAC signatures, AES-GCM."""

from __future__ import annotations

import base64
import enum
import hashlib
import hmac
import secrets
import struct
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings


class Role(str, enum.Enum):
    PERSONAL_USER = "PERSONAL_USER"
    GUARDIAN = "GUARDIAN"
    SAFETY_OPERATOR = "SAFETY_OPERATOR"
    SENIOR_SAFETY_OPERATOR = "SENIOR_SAFETY_OPERATOR"
    INCIDENT_SUPERVISOR = "INCIDENT_SUPERVISOR"
    SAFEGUARDING_SPECIALIST = "SAFEGUARDING_SPECIALIST"
    EVIDENCE_REVIEWER = "EVIDENCE_REVIEWER"
    INSTITUTIONAL_SECURITY_OFFICER = "INSTITUTIONAL_SECURITY_OFFICER"
    ORGANISATION_ADMIN = "ORGANISATION_ADMIN"
    MONITORING_PARTNER = "MONITORING_PARTNER"
    SECURITY_ADMIN = "SECURITY_ADMIN"
    COMPLIANCE_AUDITOR = "COMPLIANCE_AUDITOR"
    PLATFORM_ADMIN = "PLATFORM_ADMIN"


OPERATOR_ROLES = frozenset(
    {
        Role.SAFETY_OPERATOR,
        Role.SENIOR_SAFETY_OPERATOR,
        Role.INCIDENT_SUPERVISOR,
        Role.INSTITUTIONAL_SECURITY_OFFICER,
    }
)

SUPERVISOR_ROLES = frozenset(
    {
        Role.SENIOR_SAFETY_OPERATOR,
        Role.INCIDENT_SUPERVISOR,
        Role.INSTITUTIONAL_SECURITY_OFFICER,
    }
)

PRIVILEGED_ROLES = frozenset(
    {
        Role.SAFETY_OPERATOR,
        Role.SENIOR_SAFETY_OPERATOR,
        Role.INCIDENT_SUPERVISOR,
        Role.SAFEGUARDING_SPECIALIST,
        Role.EVIDENCE_REVIEWER,
        Role.INSTITUTIONAL_SECURITY_OFFICER,
        Role.ORGANISATION_ADMIN,
        Role.SECURITY_ADMIN,
        Role.COMPLIANCE_AUDITOR,
        Role.PLATFORM_ADMIN,
    }
)

AUDIT_READ_ROLES = frozenset(
    {
        Role.INCIDENT_SUPERVISOR,
        Role.ORGANISATION_ADMIN,
        Role.SECURITY_ADMIN,
        Role.COMPLIANCE_AUDITOR,
        Role.INSTITUTIONAL_SECURITY_OFFICER,
    }
)

EVIDENCE_REVIEW_ROLES = frozenset(
    {
        Role.EVIDENCE_REVIEWER,
        Role.INCIDENT_SUPERVISOR,
        Role.SAFEGUARDING_SPECIALIST,
    }
)

# NOTE: Platform admins and org admins do NOT automatically get evidence or private location access.

bearer_scheme = HTTPBearer(auto_error=False)


# --- Password Hashing (bcrypt) ---


def hash_password(plain_password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


# --- Token Helpers ---


def hash_opaque_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_access_token(
    *,
    subject: str,
    tenant_id: str,
    role: str,
    session_id: str,
    mfa_verified: bool = False,
) -> tuple[str, datetime]:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.access_token_expire_minutes)
    payload: dict[str, Any] = {
        "sub": subject,
        "tid": tenant_id,
        "role": role,
        "sid": session_id,
        "mfa": mfa_verified,
        "typ": "access",
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": secrets.token_hex(12),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, expires_at


def create_refresh_token() -> tuple[str, str, datetime]:
    settings = get_settings()
    raw = secrets.token_urlsafe(48)
    expires_at = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    return raw, hash_opaque_token(raw), expires_at


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "tid", "role", "sid", "exp", "typ"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token expired",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token",
        ) from exc
    if payload.get("typ") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
        )
    return payload


# --- RFC 6238 TOTP MFA (stdlib only) ---


def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def compute_totp(secret_b32: str, counter: int | None = None, step_seconds: int = 30) -> str:
    padded = secret_b32.upper() + "=" * ((8 - len(secret_b32) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    if counter is None:
        counter = int(time.time()) // step_seconds
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code:06d}"


def verify_totp(secret_b32: str, code: str, window: int = 1) -> bool:
    if not secret_b32 or not code or not code.isdigit() or len(code) != 6:
        return False
    current = int(time.time()) // 30
    for delta in range(-window, window + 1):
        expected = compute_totp(secret_b32, counter=current + delta)
        if hmac.compare_digest(expected, code):
            return True
    return False


# --- Device & Webhook Cryptographic Verification ---


def verify_ed25519_signature(public_key_b64: str, message: bytes, signature_b64: str) -> bool:
    try:
        pub_bytes = base64.b64decode(public_key_b64)
        sig_bytes = base64.b64decode(signature_b64)
        pub_key = Ed25519PublicKey.from_public_bytes(pub_bytes)
        pub_key.verify(sig_bytes, message)
        return True
    except (ValueError, TypeError, InvalidSignature):
        return False


def compute_hmac_sha256(secret: str, payload: bytes) -> str:
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def verify_hmac_sha256(secret: str, payload: bytes, signature_hex: str) -> bool:
    expected = compute_hmac_sha256(secret, payload)
    return hmac.compare_digest(expected, signature_hex.lower().strip())


# --- Envelope Encryption (AES-256-GCM) for Evidence Objects ---


def encrypt_evidence_bytes(plaintext: bytes, aad: bytes) -> tuple[bytes, bytes, str]:
    """Encrypt evidence with a per-object DEK wrapped by the master key (AES-256-GCM).

    Returns (encrypted_blob, wrapped_dek_blob, sha256_plaintext_hex).
    """
    settings = get_settings()
    master_key = settings.evidence_master_key
    dek = secrets.token_bytes(32)

    data_nonce = secrets.token_bytes(12)
    encrypted_data = data_nonce + AESGCM(dek).encrypt(data_nonce, plaintext, aad)

    wrap_nonce = secrets.token_bytes(12)
    wrapped_dek = wrap_nonce + AESGCM(master_key).encrypt(wrap_nonce, dek, aad)

    sha256_hex = hashlib.sha256(plaintext).hexdigest()
    return encrypted_data, wrapped_dek, sha256_hex


def decrypt_evidence_bytes(encrypted_data: bytes, wrapped_dek: bytes, aad: bytes) -> bytes:
    settings = get_settings()
    master_key = settings.evidence_master_key
    wrap_nonce, wrap_ct = wrapped_dek[:12], wrapped_dek[12:]
    dek = AESGCM(master_key).decrypt(wrap_nonce, wrap_ct, aad)
    data_nonce, data_ct = encrypted_data[:12], encrypted_data[12:]
    return AESGCM(dek).decrypt(data_nonce, data_ct, aad)


# --- Authenticated Principal Context ---


@dataclass(frozen=True)
class Principal:
    user_id: str
    tenant_id: str
    role: Role
    session_id: str
    mfa_verified: bool

    def has_role(self, allowed: frozenset[Role] | set[Role]) -> bool:
        return self.role in allowed


async def get_current_principal(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> Principal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    payload = decode_access_token(credentials.credentials)
    try:
        role = Role(payload["role"])
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid role claim",
        ) from exc

    # Enforce active session check via DB attached to app state or query dependency
    from sqlalchemy import select
    from app.core.database import get_session_factory, set_tenant_context
    from app.models import AuthSession, User

    factory = get_session_factory()
    async with factory() as session:
        async with session.begin():
            await set_tenant_context(session, payload["tid"])
            auth_sess = (
                await session.execute(
                    select(AuthSession).where(AuthSession.id == payload["sid"])
                )
            ).scalar_one_or_none()
            if auth_sess is None or auth_sess.revoked_at is not None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Session has been revoked",
                )
            user = (
                await session.execute(select(User).where(User.id == payload["sub"]))
            ).scalar_one_or_none()
            if user is None or user.status != "ACTIVE":
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Account is inactive",
                )

    principal = Principal(
        user_id=payload["sub"],
        tenant_id=payload["tid"],
        role=role,
        session_id=payload["sid"],
        mfa_verified=bool(payload.get("mfa", False)),
    )
    request.state.principal = principal
    return principal


def require_roles(allowed: frozenset[Role] | set[Role]):
    async def _dependency(principal: Principal = Depends(get_current_principal)) -> Principal:
        if not principal.has_role(allowed):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this action",
            )
        return principal

    return _dependency
