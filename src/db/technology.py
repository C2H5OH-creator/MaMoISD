"""Маршрутная технология: справочники, маршруты изделий, типовые техпроцессы."""
from decimal import Decimal

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.engine import get_session_factory
from src.db.errors import TreeError
from src.db.schema import (
    departments_table,
    enumeration_values_table,
    grcs_table,
    operation_classes_table,
    profession_rates_table,
    professions_table,
)

_CODE_TABLES = {
    "department": departments_table,
    "grc": grcs_table,
    "profession": professions_table,
    "operation_class": operation_classes_table,
}

_ENTITY_NAMES = {
    "department": "Подразделение",
    "grc": "ГРЦ",
    "profession": "Профессия",
    "operation_class": "Класс операции",
}


async def _get_row(session: AsyncSession, table, row_id: int):
    return (await session.execute(select(table).where(table.c.id == row_id))).mappings().first()


async def _code_taken(session: AsyncSession, table, code: str, exclude_id: int | None = None) -> bool:
    stmt = select(table.c.id).where(func.lower(func.btrim(table.c.code)) == code.strip().lower())
    if exclude_id is not None:
        stmt = stmt.where(table.c.id != exclude_id)
    return await session.scalar(stmt) is not None


async def _require_code_free(session: AsyncSession, kind: str, code: str, exclude_id: int | None = None) -> None:
    if await _code_taken(session, _CODE_TABLES[kind], code, exclude_id):
        raise TreeError(f"Нельзя сохранить {_ENTITY_NAMES[kind].lower()}: обозначение '{code}' уже используется")


async def _create_dictionary_row(
    kind: str,
    *,
    code: str,
    name: str,
    description: str | None,
    extra_values: dict[str, object] | None = None,
) -> dict[str, object]:
    table = _CODE_TABLES[kind]
    async with get_session_factory()() as session:
        await _require_code_free(session, kind, code)
        values: dict[str, object] = {"code": code.strip(), "name": name.strip()}
        if description:
            values["description"] = description.strip()
        if extra_values:
            values.update(extra_values)
        result = await session.execute(pg_insert(table).values(**values).returning(table))
        await session.commit()
        return dict(result.mappings().one())


async def _list_dictionary_rows(kind: str) -> list[dict[str, object]]:
    table = _CODE_TABLES[kind]
    async with get_session_factory()() as session:
        rows = (await session.execute(select(table).order_by(table.c.id))).mappings().all()
        return [dict(row) for row in rows]


async def _get_dictionary_row(kind: str, row_id: int) -> dict[str, object]:
    table = _CODE_TABLES[kind]
    async with get_session_factory()() as session:
        row = await _get_row(session, table, row_id)
        if row is None:
            raise TreeError(f"{_ENTITY_NAMES[kind]} с id={row_id} не найдено")
        return dict(row)


async def _update_dictionary_row(
    kind: str,
    row_id: int,
    *,
    code: str,
    name: str,
    description: str | None,
    extra_values: dict[str, object] | None = None,
) -> dict[str, object]:
    table = _CODE_TABLES[kind]
    async with get_session_factory()() as session:
        if await _get_row(session, table, row_id) is None:
            raise TreeError(f"Нельзя изменить {_ENTITY_NAMES[kind].lower()}: id={row_id} не найдено")
        await _require_code_free(session, kind, code, exclude_id=row_id)
        values: dict[str, object] = {"code": code.strip(), "name": name.strip(), "description": description.strip() if description else None}
        if extra_values:
            values.update(extra_values)
        result = await session.execute(update(table).where(table.c.id == row_id).values(**values).returning(table))
        await session.commit()
        return dict(result.mappings().one())


async def create_department(*, code: str, name: str, description: str | None = None) -> dict[str, object]:
    return await _create_dictionary_row("department", code=code, name=name, description=description)


async def list_departments() -> list[dict[str, object]]:
    return await _list_dictionary_rows("department")


async def get_department(department_id: int) -> dict[str, object]:
    return await _get_dictionary_row("department", department_id)


async def update_department(department_id: int, *, code: str, name: str, description: str | None = None) -> dict[str, object]:
    return await _update_dictionary_row("department", department_id, code=code, name=name, description=description)


async def delete_department(department_id: int) -> None:
    async with get_session_factory()() as session:
        if await _get_row(session, departments_table, department_id) is None:
            raise TreeError(f"Нельзя удалить подразделение: id={department_id} не найдено")
        used = await session.scalar(select(grcs_table.c.id).where(grcs_table.c.department_id == department_id))
        if used is not None:
            raise TreeError("Нельзя удалить подразделение: к нему привязаны ГРЦ")
        await session.execute(delete(departments_table).where(departments_table.c.id == department_id))
        await session.commit()


async def create_grc(
    *, code: str, name: str, description: str | None = None, department_id: int | None = None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        if department_id is not None and await _get_row(session, departments_table, department_id) is None:
            raise TreeError(f"Подразделение с id={department_id} не найдено")
    return await _create_dictionary_row(
        "grc", code=code, name=name, description=description,
        extra_values={"department_id": department_id},
    )


async def list_grcs() -> list[dict[str, object]]:
    return await _list_dictionary_rows("grc")


async def get_grc(grc_id: int) -> dict[str, object]:
    return await _get_dictionary_row("grc", grc_id)


async def update_grc(
    grc_id: int, *, code: str, name: str, description: str | None = None, department_id: int | None = None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        if department_id is not None and await _get_row(session, departments_table, department_id) is None:
            raise TreeError(f"Подразделение с id={department_id} не найдено")
    return await _update_dictionary_row(
        "grc", grc_id, code=code, name=name, description=description,
        extra_values={"department_id": department_id},
    )


async def delete_grc(grc_id: int) -> None:
    async with get_session_factory()() as session:
        if await _get_row(session, grcs_table, grc_id) is None:
            raise TreeError(f"Нельзя удалить ГРЦ: id={grc_id} не найдено")
        await session.execute(delete(grcs_table).where(grcs_table.c.id == grc_id))
        await session.commit()


async def create_profession(*, code: str, name: str, description: str | None = None) -> dict[str, object]:
    return await _create_dictionary_row("profession", code=code, name=name, description=description)


async def list_professions() -> list[dict[str, object]]:
    return await _list_dictionary_rows("profession")


async def get_profession(profession_id: int) -> dict[str, object]:
    return await _get_dictionary_row("profession", profession_id)


async def update_profession(profession_id: int, *, code: str, name: str, description: str | None = None) -> dict[str, object]:
    return await _update_dictionary_row("profession", profession_id, code=code, name=name, description=description)


async def delete_profession(profession_id: int) -> None:
    async with get_session_factory()() as session:
        if await _get_row(session, professions_table, profession_id) is None:
            raise TreeError(f"Нельзя удалить профессию: id={profession_id} не найдено")
        await session.execute(delete(professions_table).where(professions_table.c.id == profession_id))
        await session.commit()


async def set_profession_rate(profession_id: int, qualification_id: int, hourly_rate: Decimal) -> dict[str, object]:
    if hourly_rate < 0:
        raise TreeError("Ставка не может быть отрицательной")
    async with get_session_factory()() as session:
        if await _get_row(session, professions_table, profession_id) is None:
            raise TreeError(f"Профессия с id={profession_id} не найдена")
        qualification = await _get_row(session, enumeration_values_table, qualification_id)
        if qualification is None:
            raise TreeError(f"Значение квалификации с id={qualification_id} не найдено")
        if qualification["item_type"] != "value":
            raise TreeError("Ставка задаётся только на конечное значение перечисления")
        result = await session.execute(
            pg_insert(profession_rates_table)
            .values(profession_id=profession_id, qualification_id=qualification_id, hourly_rate=hourly_rate)
            .on_conflict_do_update(
                index_elements=["profession_id", "qualification_id"],
                set_={"hourly_rate": hourly_rate},
            )
            .returning(profession_rates_table)
        )
        await session.commit()
        return dict(result.mappings().one())


async def list_profession_rates(profession_id: int | None = None) -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        stmt = (
            select(
                profession_rates_table.c.profession_id,
                professions_table.c.name.label("profession_name"),
                profession_rates_table.c.qualification_id,
                enumeration_values_table.c.value.label("qualification"),
                profession_rates_table.c.hourly_rate,
            )
            .join(professions_table, professions_table.c.id == profession_rates_table.c.profession_id)
            .join(enumeration_values_table, enumeration_values_table.c.id == profession_rates_table.c.qualification_id)
            .order_by(profession_rates_table.c.profession_id, profession_rates_table.c.qualification_id)
        )
        if profession_id is not None:
            stmt = stmt.where(profession_rates_table.c.profession_id == profession_id)
        rows = (await session.execute(stmt)).mappings().all()
        return [dict(row) for row in rows]


async def delete_profession_rate(profession_id: int, qualification_id: int) -> None:
    async with get_session_factory()() as session:
        result = await session.execute(
            delete(profession_rates_table).where(
                profession_rates_table.c.profession_id == profession_id,
                profession_rates_table.c.qualification_id == qualification_id,
            )
        )
        await session.commit()
        if result.rowcount == 0:
            raise TreeError("Ставка для пары профессия/квалификация не найдена")


async def _class_has_ancestor(session: AsyncSession, class_id: int, ancestor_candidate: int) -> bool:
    current = ancestor_candidate
    visited: set[int] = set()
    while current is not None and current not in visited:
        if current == class_id:
            return True
        visited.add(current)
        current = await session.scalar(
            select(operation_classes_table.c.parent_id).where(operation_classes_table.c.id == current)
        )
    return False


async def create_operation_class(
    *, code: str, name: str, description: str | None = None, parent_id: int | None = None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        if parent_id is not None:
            parent = await _get_row(session, operation_classes_table, parent_id)
            if parent is None:
                raise TreeError(f"Класс операции с id={parent_id} не найден")
    return await _create_dictionary_row(
        "operation_class", code=code, name=name, description=description,
        extra_values={"parent_id": parent_id},
    )


async def list_operation_classes() -> list[dict[str, object]]:
    return await _list_dictionary_rows("operation_class")


async def get_operation_class(operation_class_id: int) -> dict[str, object]:
    return await _get_dictionary_row("operation_class", operation_class_id)


async def update_operation_class(
    operation_class_id: int, *, code: str, name: str, description: str | None = None, parent_id: int | None = None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        if await _get_row(session, operation_classes_table, operation_class_id) is None:
            raise TreeError(f"Нельзя изменить класс операции: id={operation_class_id} не найдено")
        if parent_id is not None:
            if await _get_row(session, operation_classes_table, parent_id) is None:
                raise TreeError(f"Класс операции с id={parent_id} не найден")
            if await _class_has_ancestor(session, operation_class_id, parent_id):
                raise TreeError("Перемещение класса операции создаёт цикл")
    return await _update_dictionary_row(
        "operation_class", operation_class_id, code=code, name=name, description=description,
        extra_values={"parent_id": parent_id},
    )


async def delete_operation_class(operation_class_id: int) -> None:
    async with get_session_factory()() as session:
        if await _get_row(session, operation_classes_table, operation_class_id) is None:
            raise TreeError(f"Нельзя удалить класс операции: id={operation_class_id} не найдено")
        child = await session.scalar(
            select(operation_classes_table.c.id).where(operation_classes_table.c.parent_id == operation_class_id)
        )
        if child is not None:
            raise TreeError("Нельзя удалить класс операции: у него есть подклассы")
        await session.execute(delete(operation_classes_table).where(operation_classes_table.c.id == operation_class_id))
        await session.commit()
