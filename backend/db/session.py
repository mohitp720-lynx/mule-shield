"""
db/session.py
-------------
SQLAlchemy async engine, session factory, and FastAPI dependency.

Usage in FastAPI endpoint:
    async def my_route(db: AsyncSession = Depends(get_db)):
        result = await db.execute(select(Account))
        ...

The DATABASE_URL env var must be a PostgreSQL async URL:
    postgresql+asyncpg://user:password@host:port/dbname

If DATABASE_URL is not set, DB features are gracefully disabled and the
backend falls back to in-memory heuristics only (useful for cold demo).
"""

import os
import logging

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy import text

from .models import Base

logger = logging.getLogger(__name__)

# ── engine ────────────────────────────────────────────────────────────────────

_raw_url = os.getenv("DATABASE_URL", "")

# Support both plain postgres:// (Supabase/Neon) and postgresql+asyncpg://
if _raw_url.startswith("postgres://"):
    _raw_url = _raw_url.replace("postgres://", "postgresql+asyncpg://", 1)
elif _raw_url.startswith("postgresql://") and "+asyncpg" not in _raw_url:
    _raw_url = _raw_url.replace("postgresql://", "postgresql+asyncpg://", 1)

_db_enabled = bool(_raw_url)

if _db_enabled:
    engine = create_async_engine(
        _raw_url,
        echo=False,          # Set True for SQL query logging during dev
        pool_size=5,
        max_overflow=10,
        pool_pre_ping=True,  # Detect stale connections on free-tier Neon/Supabase
    )
    AsyncSessionLocal = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autocommit=False,
        autoflush=False,
    )
    logger.info("✅ Database engine created (%s)", _raw_url.split("@")[-1])
else:
    engine = None  # type: ignore[assignment]
    AsyncSessionLocal = None  # type: ignore[assignment]
    logger.warning(
        "⚠️  DATABASE_URL not set — running without persistent storage. "
        "Set DATABASE_URL env var (postgresql+asyncpg://...) to enable Postgres."
    )


# ── table creation ────────────────────────────────────────────────────────────

async def create_all_tables() -> None:
    """
    Create all ORM tables if they don't already exist.
    Called once at application startup (lifespan context manager in main.py).
    In production, prefer running Alembic migrations instead.
    """
    if not _db_enabled or engine is None:
        logger.warning("Skipping table creation — no DATABASE_URL configured.")
        return
    try:
        async with engine.begin() as conn:
            # Verify connectivity first
            await conn.execute(text("SELECT 1"))
            await conn.run_sync(Base.metadata.create_all)
        logger.info("✅ Database tables verified / created.")
    except Exception as exc:
        logger.error("❌ Database connection failed: %s", exc)
        logger.warning("Continuing without database — GNN inference still works in-memory.")


# ── FastAPI dependency ────────────────────────────────────────────────────────

async def get_db():
    """
    FastAPI dependency that yields an async DB session.
    If the database is not configured, yields None so endpoints
    can gracefully fall back to in-memory data.
    """
    if not _db_enabled or AsyncSessionLocal is None:
        yield None
        return

    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
