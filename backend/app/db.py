from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from .config import get_settings


class Base(DeclarativeBase):
    pass


def _engine_args(url: str) -> tuple[str, dict]:
    """asyncpg does not understand libpq's ?sslmode=... (Neon, Render external URLs): map it to ssl=."""
    from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

    if not url.startswith("postgresql+asyncpg://"):
        return url, {}
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query))
    sslmode = query.pop("sslmode", None)
    query.pop("channel_binding", None)
    connect_args = {}
    if sslmode in ("require", "verify-ca", "verify-full", "prefer"):
        connect_args["ssl"] = "require" if sslmode in ("require", "prefer") else True
    if "-pooler" in (parts.hostname or ""):
        # PgBouncer in transaction mode (Neon pooled URL) cannot keep prepared statements
        connect_args["statement_cache_size"] = 0
        query["prepared_statement_cache_size"] = "0"
    return urlunsplit(parts._replace(query=urlencode(query))), connect_args


_settings = get_settings()
_url, _connect_args = _engine_args(_settings.database_url)
engine = create_async_engine(_url, pool_pre_ping=True, pool_recycle=300, connect_args=_connect_args)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


async def init_db() -> None:
    from . import models  # noqa: F401  (register tables)

    from .migrate import migrate

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await migrate(engine)
