"""Async SQLAlchemy 2.x database engine and session management.

Supports PostgreSQL (asyncpg, production/Docker) and SQLite (aiosqlite, local dev/tests).
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine(database_url: str | None = None) -> AsyncEngine:
    global _engine
    if _engine is not None and database_url is None:
        return _engine

    url = database_url or get_settings().database_url
    is_sqlite = url.startswith("sqlite")
    kwargs: dict = {"echo": False, "future": True}
    if not is_sqlite:
        kwargs["pool_pre_ping"] = True
        kwargs["pool_size"] = 10
        kwargs["max_overflow"] = 20

    engine = create_async_engine(url, **kwargs)
    if is_sqlite:
        @event.listens_for(engine.sync_engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.close()

    if database_url is None:
        _engine = engine
    return engine


def get_session_factory(engine: AsyncEngine | None = None) -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is not None and engine is None:
        return _session_factory
    factory = async_sessionmaker(
        bind=engine or get_engine(),
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    if engine is None:
        _session_factory = factory
    return factory


async def set_tenant_context(session: AsyncSession, tenant_id: str) -> None:
    """Set transaction-scoped PostgreSQL RLS tenant context (`is_local=true`).

    Transaction-local scope prevents tenant leakage across pooled connections.
    """
    if not tenant_id:
        raise ValueError("tenant_id must be non-empty when setting RLS context")
    bind = session.get_bind()
    if bind.dialect.name == "postgresql":
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :tenant_id, true)"),
            {"tenant_id": tenant_id},
        )


async def reset_tenant_context(session: AsyncSession) -> None:
    """Explicitly clear RLS tenant context (defense-in-depth on pooled connections)."""
    bind = session.get_bind()
    if bind.dialect.name == "postgresql":
        await session.execute(text("RESET app.current_tenant_id"))


async def get_db(request: Request) -> AsyncGenerator[AsyncSession, None]:
    """Yield an async DB session with transaction-scoped RLS context when authenticated.

    Extracts verified JWT `tid` claim (never trusts arbitrary client headers/body) and
    applies `set_config('app.current_tenant_id', ..., true)` before protected queries run.
    """
    factory = get_session_factory()
    async with factory() as session:
        try:
            # Avoid circular import with security.py
            from app.core.security import decode_access_token

            auth_header = request.headers.get("authorization") or ""
            if auth_header.lower().startswith("bearer "):
                raw_token = auth_header[7:].strip()
                if raw_token:
                    try:
                        payload = decode_access_token(raw_token)
                        tid = payload.get("tid")
                        if isinstance(tid, str) and tid:
                            await set_tenant_context(session, tid)
                    except HTTPException:
                        # Auth dependency will reject invalid/expired tokens with 401
                        pass
            yield session
        finally:
            try:
                await reset_tenant_context(session)
            except Exception:
                pass
            await session.close()


from contextlib import asynccontextmanager


@asynccontextmanager
async def tenant_scoped_session(tenant_id: str) -> AsyncGenerator[AsyncSession, None]:
    """Open an explicit transaction-scoped DB session bound to `tenant_id` for workers/jobs."""
    if not tenant_id:
        raise ValueError("tenant_id is required for tenant_scoped_session")
    factory = get_session_factory()
    async with factory() as session:
        try:
            await set_tenant_context(session, tenant_id)
            yield session
        finally:
            try:
                await reset_tenant_context(session)
            except Exception:
                pass
            await session.close()


async def reset_engine() -> None:
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None
