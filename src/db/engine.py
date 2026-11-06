import os

from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from settings import POSTGRES_CREDS

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_postgres_creds() -> dict[str, str]:
    return {
        "user": os.getenv("POSTGRES_USER", POSTGRES_CREDS["user"]),
        "password": os.getenv("POSTGRES_PASSWORD", POSTGRES_CREDS["password"]),
        "host": os.getenv("POSTGRES_HOST", POSTGRES_CREDS["host"]),
        "port": os.getenv("POSTGRES_PORT", POSTGRES_CREDS["port"]),
        "database": os.getenv("POSTGRES_DB", POSTGRES_CREDS["database"]),
    }


def build_database_url(database: str | None = None) -> str:
    creds = get_postgres_creds()
    db_name = database or creds["database"]
    return URL.create(
        "postgresql+asyncpg",
        username=creds["user"],
        password=creds["password"],
        host=creds["host"],
        port=int(creds["port"]),
        database=db_name,
    ).render_as_string(hide_password=False)


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        _engine = create_async_engine(
            build_database_url(),
            echo=False,
            pool_pre_ping=True,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            expire_on_commit=False,
        )
    return _session_factory


async def close_engine() -> None:
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None
