"""Запуск: python -m src.db.audit_specifications > specification-audit.json."""

import asyncio
import json
import sys
from datetime import datetime
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.exc import SQLAlchemyError

from src.db.engine import build_database_url
from src.db.specification_transfer import plan_specification_transfer


async def audit_specifications(engine: AsyncEngine) -> dict:
    """Один согласованный снимок; PostgreSQL запрещает запись в этой транзакции."""
    async with engine.connect() as connection:
        connection = await connection.execution_options(isolation_level="REPEATABLE READ")
        async with connection.begin():
            await connection.execute(text("SET TRANSACTION READ ONLY"))
            revisions = list((await connection.execute(text("SELECT version_num FROM alembic_version"))).scalars())
            if len(revisions) != 1 or revisions[0] not in {"0003", "0004"}:
                raise RuntimeError(
                    "Аудит рассчитан на схему ревизии 0003 или 0004 до переноса; "
                    "проверьте alembic current"
                )
            revision = revisions[0]
            queries = {
                "specifications": "SELECT *, lower(btrim(name)) AS normalized_name, lower(btrim(custom_unit_full_name)) AS normalized_unit_full_name, btrim(custom_unit_short_name) AS normalized_unit_short_name FROM specifications ORDER BY id",
                "parameters": "SELECT *, lower(btrim(name)) AS normalized_name, lower(btrim(code)) AS normalized_code FROM parameters ORDER BY id",
                "measurement_units": "SELECT *, lower(btrim(full_name)) AS normalized_full_name, btrim(short_name) AS normalized_short_name FROM measurement_units ORDER BY id",
                "enumeration_values": "SELECT * FROM enumeration_values ORDER BY id",
                "products": "SELECT id, category_id FROM products ORDER BY id",
                "product_specifications": "SELECT * FROM product_specifications ORDER BY product_id, specification_id",
                "category_parameters": "SELECT * FROM category_parameters ORDER BY id",
                "product_parameter_values": "SELECT * FROM product_parameter_values ORDER BY id",
            }
            snapshot = {}
            for name, query in queries.items():
                snapshot[name] = [dict(row) for row in (await connection.execute(text(query))).mappings()]
            return plan_specification_transfer(snapshot, revision=revision)


def _json_value(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"Неподдерживаемый тип отчёта: {type(value).__name__}")


async def _run() -> int:
    engine = create_async_engine(build_database_url())
    try:
        report = await audit_specifications(engine)
        print(json.dumps(report, ensure_ascii=False, indent=2, default=_json_value))
        return 0 if report["ready"] else 2
    finally:
        await engine.dispose()


def main() -> int:
    if len(sys.argv) > 1:
        print("Запуск: python -m src.db.audit_specifications > specification-audit.json", file=sys.stderr)
        return 0 if sys.argv[1:] == ["--help"] else 1
    try:
        return asyncio.run(_run())
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        return 1
    except (SQLAlchemyError, OSError, ValueError) as error:
        # URL подключения и SQL-параметры не должны попасть в диагностический вывод.
        print(f"Не удалось прочитать БД ({type(error).__name__}); проверьте подключение и ревизию Alembic", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
