"""Доступ к изолированным БД для проверок миграций и ограничений."""

import asyncio
import json

import asyncpg

from src.db.engine import get_postgres_creds


async def _connect(database):
    creds = get_postgres_creds()
    return await asyncpg.connect(
        user=creds["user"], password=creds["password"], host=creds["host"],
        port=int(creds["port"]), database=database,
    )


def _query(database, sql, *args):
    async def run():
        connection = await _connect(database)
        try:
            return await connection.fetch(sql, *args)
        finally:
            await connection.close()
    return asyncio.run(run())


def _snapshot(database):
    tables = _query(database, "SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename <> 'alembic_version' ORDER BY tablename")
    return {
        row["tablename"]: _query(
            database, f'SELECT to_jsonb(t) AS row FROM "{row["tablename"]}" t ORDER BY to_jsonb(t)::text'
        ) for row in tables
    }


def _drop_column(rows, column):
    """Строки _snapshot ({'row': jsonb-текст}) без ключа column внутри JSON.

    Позволяет сравнивать снапшоты до/после миграции, добавляющей nullable-столбец.
    """
    return [
        {"row": json.dumps(
            {key: value for key, value in json.loads(row["row"]).items() if key != column},
            ensure_ascii=False,
        )}
        for row in rows
    ]
