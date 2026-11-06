"""Проверка исходной схемы перед включением существующей БД в историю."""

import json
from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.util import CommandError
from sqlalchemy import MetaData, inspect, text
from sqlalchemy.engine import Connection


def validate_baseline(connection: Connection, metadata: MetaData) -> None:
    if connection.scalar(text("SELECT current_schema()")) != "public":
        raise CommandError("Подключение исходной схемы поддерживается только в public")

    unvalidated = connection.scalars(text(
        "SELECT conname FROM pg_constraint "
        "WHERE connamespace = 'public'::regnamespace AND NOT convalidated"
    )).all()
    if unvalidated:
        raise CommandError(
            "Схема не соответствует исходной ревизии 0001; "
            f"есть непроверенные ограничения: {unvalidated}. Подключение отменено."
        )

    differences = compare_metadata(
        MigrationContext.configure(
            connection, opts={"compare_type": True, "compare_server_default": True}
        ),
        metadata,
    )
    inspector = inspect(connection)
    expected_checks = json.loads(
        Path(__file__).with_name("baseline_checks.json").read_text(encoding="utf-8")
    )
    for table in metadata.sorted_tables:
        if not inspector.has_table(table.name):
            continue
        actual_pk = inspector.get_pk_constraint(table.name)["constrained_columns"]
        if actual_pk != [column.name for column in table.primary_key.columns]:
            differences.append(("primary_key", table.name, actual_pk))
        if [column.name for column in table.primary_key.columns] == ["id"]:
            # Autogenerate пропускает defaults у SERIAL PK; проверяем их отдельно.
            id_column = next((
                column for column in inspector.get_columns(table.name) if column["name"] == "id"
            ), None)
            if id_column is not None:
                sequence = connection.scalar(text(
                    "SELECT pg_get_serial_sequence(:table, 'id')::regclass::text"
                ), {"table": table.name})
                if sequence is None or id_column["default"] != f"nextval('{sequence}'::regclass)":
                    differences.append(("serial_default", table.name, id_column["default"]))
        actual_checks = {
            check["name"]: " ".join(check["sqltext"].split())
            for check in inspector.get_check_constraints(table.name)
        }
        if actual_checks != expected_checks[table.name]:
            differences.append(("check_constraints", table.name, actual_checks))

    if differences:
        raise CommandError(
            "Схема не соответствует исходной ревизии 0001; подключение отменено. "
            f"Расхождения: {differences!r}. Нужна отдельная миграция этой версии БД."
        )

    roots = connection.execute(text(
        "SELECT id, name FROM categories WHERE parent_id IS NULL"
    )).all()
    if len(roots) != 1 or roots[0].name != "Комплектующие ПК и серверов":
        raise CommandError("Подключение отменено: отсутствует единственный корректный корень категорий")
    unreachable = connection.scalar(text(
        "WITH RECURSIVE reachable AS ("
        "SELECT id FROM categories WHERE parent_id IS NULL "
        "UNION SELECT c.id FROM categories c JOIN reachable r ON c.parent_id = r.id"
        ") SELECT count(*) FROM categories WHERE id NOT IN (SELECT id FROM reachable)"
    ))
    if unreachable:
        raise CommandError("Подключение отменено: в дереве категорий есть недостижимые вершины или циклы")
