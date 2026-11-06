"""Проверка версии БД; обновления выполняются отдельно командой Alembic."""

from pathlib import Path

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy.ext.asyncio import AsyncConnection

from src.db.engine import get_engine, get_session_factory
from src.db.root import get_root_category_id


def get_alembic_config() -> Config:
    return Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))


async def check_schema_revision(connection: AsyncConnection) -> None:
    expected = set(ScriptDirectory.from_config(get_alembic_config()).get_heads())
    actual = set(await connection.run_sync(
        lambda conn: MigrationContext.configure(conn).get_current_heads()
    ))
    if actual != expected:
        raise RuntimeError(
            f"Версия БД {sorted(actual)} не соответствует приложению {sorted(expected)}. "
            "Перед запуском выполните alembic upgrade head. "
            "Для БД без истории используйте проверяемое подключение исходной схемы."
        )


async def check_database_ready() -> None:
    async with get_engine().connect() as connection:
        await check_schema_revision(connection)
    async with get_session_factory()() as session:
        await get_root_category_id(session)
