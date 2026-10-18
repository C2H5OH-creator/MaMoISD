from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.engine import get_session_factory
from src.db.errors import TreeError
from src.db.helpers import (
    _get_enumeration_row,
    _get_enumeration_value_row,
    _row_to_enumeration_dict,
    _row_to_enumeration_value_dict,
)
from src.db.schema import (
    enumeration_values_table,
    enumerations_table,
    parameters_table,
    product_parameter_values_table,
)


async def _enumeration_exists_with_name(
    session: AsyncSession,
    *,
    name: str,
    exclude_id: int | None = None,
) -> bool:
    stmt = select(enumerations_table.c.id).where(
        func.lower(enumerations_table.c.name) == name.lower(),
    )
    if exclude_id is not None:
        stmt = stmt.where(enumerations_table.c.id != exclude_id)
    return await session.scalar(stmt) is not None


async def _enumeration_value_exists(
    session: AsyncSession,
    *,
    enum_id: int,
    value: str,
    exclude_id: int | None = None,
) -> bool:
    stmt = select(enumeration_values_table.c.id).where(
        enumeration_values_table.c.enum_id == enum_id,
        func.lower(enumeration_values_table.c.value) == value.lower(),
    )
    if exclude_id is not None:
        stmt = stmt.where(enumeration_values_table.c.id != exclude_id)
    return await session.scalar(stmt) is not None


async def _enumeration_child_item_exists(
    session: AsyncSession,
    *,
    enum_id: int,
    child_enum_id: int,
    exclude_id: int | None = None,
) -> bool:
    stmt = select(enumeration_values_table.c.id).where(
        enumeration_values_table.c.enum_id == enum_id,
        enumeration_values_table.c.item_type == "enum",
        enumeration_values_table.c.child_enum_id == child_enum_id,
    )
    if exclude_id is not None:
        stmt = stmt.where(enumeration_values_table.c.id != exclude_id)
    return await session.scalar(stmt) is not None


async def _enumeration_contains_child(
    session: AsyncSession,
    *,
    enum_id: int,
    target_enum_id: int,
) -> bool:
    pending = [enum_id]
    visited: set[int] = set()

    while pending:
        current_enum_id = pending.pop()
        if current_enum_id in visited:
            continue
        visited.add(current_enum_id)

        result = await session.execute(
            select(enumeration_values_table.c.child_enum_id).where(
                enumeration_values_table.c.enum_id == current_enum_id,
                enumeration_values_table.c.item_type == "enum",
            )
        )
        for row in result:
            if row.child_enum_id is None:
                continue
            child_enum_id = int(row.child_enum_id)
            if child_enum_id == target_enum_id:
                return True
            pending.append(child_enum_id)

    return False


async def create_enumeration(
    *,
    name: str,
    description: str | None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        if await _enumeration_exists_with_name(session, name=name):
            raise TreeError(f"Нельзя создать перечисление: имя '{name}' уже используется")

        result = await session.execute(
            insert(enumerations_table)
            .values(
                name=name.strip(),
                description=description.strip() if description else None,
            )
            .returning(enumerations_table)
        )
        await session.commit()
        row = result.mappings().one()
        return _row_to_enumeration_dict(row)


async def list_enumerations() -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        result = await session.execute(
            select(enumerations_table).order_by(enumerations_table.c.name, enumerations_table.c.id)
        )
        return [_row_to_enumeration_dict(row) for row in result.mappings().all()]


async def get_enumeration(enumeration_id: int) -> dict[str, object]:
    async with get_session_factory()() as session:
        row = await _get_enumeration_row(session, enumeration_id)
        if row is None:
            raise TreeError(f"Перечисление с id={enumeration_id} не найдено")
        return _row_to_enumeration_dict(row)


async def update_enumeration(
    enumeration_id: int,
    *,
    name: str,
    description: str | None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        enumeration = await _get_enumeration_row(session, enumeration_id)
        if enumeration is None:
            raise TreeError(f"Нельзя изменить перечисление: id={enumeration_id} не найдено")

        if await _enumeration_exists_with_name(
            session,
            name=name,
            exclude_id=enumeration_id,
        ):
            raise TreeError(f"Нельзя изменить перечисление: имя '{name}' уже используется")

        result = await session.execute(
            update(enumerations_table)
            .where(enumerations_table.c.id == enumeration_id)
            .values(
                name=name.strip(),
                description=description.strip() if description else None,
                updated_at=func.now(),
            )
            .returning(enumerations_table)
        )
        await session.commit()
        row = result.mappings().one()
        return _row_to_enumeration_dict(row)


async def delete_enumeration(enumeration_id: int) -> None:
    async with get_session_factory()() as session:
        enumeration = await _get_enumeration_row(session, enumeration_id)
        if enumeration is None:
            raise TreeError(f"Нельзя удалить перечисление: id={enumeration_id} не найдено")

        used_parameter_id = await session.scalar(
            select(parameters_table.c.id).where(parameters_table.c.enum_id == enumeration_id)
        )
        if used_parameter_id is not None:
            raise TreeError("Нельзя удалить перечисление: оно используется в параметрах")

        await session.execute(
            delete(enumerations_table).where(enumerations_table.c.id == enumeration_id)
        )
        await session.commit()


async def list_enumeration_values(enum_id: int) -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        enumeration = await _get_enumeration_row(session, enum_id)
        if enumeration is None:
            raise TreeError(f"Перечисление с id={enum_id} не найдено")

        result = await session.execute(
            select(
                enumeration_values_table.c.id,
                enumeration_values_table.c.enum_id,
                enumeration_values_table.c.item_type,
                enumeration_values_table.c.value,
                enumeration_values_table.c.child_enum_id,
                enumerations_table.c.name.label("child_name"),
                enumerations_table.c.description.label("child_description"),
                enumeration_values_table.c.priority,
                enumeration_values_table.c.description,
                enumeration_values_table.c.created_at,
                enumeration_values_table.c.updated_at,
            )
            .outerjoin(
                enumerations_table,
                enumerations_table.c.id == enumeration_values_table.c.child_enum_id,
            )
            .where(enumeration_values_table.c.enum_id == enum_id)
            .order_by(
                enumeration_values_table.c.priority,
                enumeration_values_table.c.value,
                enumerations_table.c.name,
                enumeration_values_table.c.id,
            )
        )
        return [_row_to_enumeration_value_dict(row) for row in result.mappings().all()]


async def create_enumeration_value(
    *,
    enum_id: int,
    item_type: str,
    value: str | None,
    child_enum_id: int | None,
    priority: int,
    description: str | None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        enumeration = await _get_enumeration_row(session, enum_id)
        if enumeration is None:
            raise TreeError(
                f"Нельзя создать значение перечисления: перечисление с id={enum_id} не найдено"
            )

        values: dict[str, object] = {
            "enum_id": enum_id,
            "item_type": item_type,
            "priority": priority,
            "description": description.strip() if description else None,
        }
        if item_type == "value":
            if value is None:
                raise TreeError("Нельзя создать значение перечисления: поле value обязательно")
            if await _enumeration_value_exists(session, enum_id=enum_id, value=value):
                raise TreeError(
                    f"Нельзя создать значение перечисления: значение '{value}' уже существует в перечислении id={enum_id}"
                )
            values["value"] = value.strip()
        elif item_type == "enum":
            if child_enum_id is None:
                raise TreeError("Нельзя создать значение перечисления: поле child_enum_id обязательно")
            child_enumeration = await _get_enumeration_row(session, child_enum_id)
            if child_enumeration is None:
                raise TreeError(
                    f"Нельзя создать значение перечисления: дочернее перечисление id={child_enum_id} не найдено"
                )
            if enum_id == child_enum_id:
                raise TreeError("Нельзя добавить перечисление внутрь самого себя")
            if await _enumeration_child_item_exists(
                session,
                enum_id=enum_id,
                child_enum_id=child_enum_id,
            ):
                raise TreeError(
                    f"Нельзя создать значение перечисления: enum id={child_enum_id} уже добавлен в перечисление id={enum_id}"
                )
            if await _enumeration_contains_child(
                session,
                enum_id=child_enum_id,
                target_enum_id=enum_id,
            ):
                raise TreeError("Нельзя добавить вложенное перечисление: операция создает цикл")
            values["child_enum_id"] = child_enum_id
        else:
            raise TreeError("Нельзя создать значение перечисления: неизвестный item_type")

        result = await session.execute(
            insert(enumeration_values_table)
            .values(**values)
            .returning(enumeration_values_table.c.id)
        )
        value_id = int(result.scalar_one())
        await session.commit()
        return await get_enumeration_value(value_id)


async def get_enumeration_value(value_id: int) -> dict[str, object]:
    async with get_session_factory()() as session:
        result = await session.execute(
            select(
                enumeration_values_table.c.id,
                enumeration_values_table.c.enum_id,
                enumeration_values_table.c.item_type,
                enumeration_values_table.c.value,
                enumeration_values_table.c.child_enum_id,
                enumerations_table.c.name.label("child_name"),
                enumerations_table.c.description.label("child_description"),
                enumeration_values_table.c.priority,
                enumeration_values_table.c.description,
                enumeration_values_table.c.created_at,
                enumeration_values_table.c.updated_at,
            )
            .outerjoin(
                enumerations_table,
                enumerations_table.c.id == enumeration_values_table.c.child_enum_id,
            )
            .where(enumeration_values_table.c.id == value_id)
        )
        row = result.mappings().first()
        if row is None:
            raise TreeError(f"Значение перечисления с id={value_id} не найдено")
        return _row_to_enumeration_value_dict(row)


async def update_enumeration_value(
    value_id: int,
    *,
    item_type: str,
    value: str | None,
    child_enum_id: int | None,
    priority: int,
    description: str | None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        enumeration_value = await _get_enumeration_value_row(session, value_id)
        if enumeration_value is None:
            raise TreeError(f"Нельзя изменить значение перечисления: id={value_id} не найден")

        enum_id = int(enumeration_value["enum_id"])
        values: dict[str, object] = {
            "item_type": item_type,
            "value": None,
            "child_enum_id": None,
            "priority": priority,
            "description": description.strip() if description else None,
            "updated_at": func.now(),
        }
        if item_type == "value":
            if value is None:
                raise TreeError("Нельзя изменить значение перечисления: поле value обязательно")
            if await _enumeration_value_exists(
                session,
                enum_id=enum_id,
                value=value,
                exclude_id=value_id,
            ):
                raise TreeError(
                    f"Нельзя изменить значение перечисления: значение '{value}' уже существует в перечислении id={enum_id}"
                )
            values["value"] = value.strip()
        elif item_type == "enum":
            if child_enum_id is None:
                raise TreeError("Нельзя изменить значение перечисления: поле child_enum_id обязательно")
            child_enumeration = await _get_enumeration_row(session, child_enum_id)
            if child_enumeration is None:
                raise TreeError(
                    f"Нельзя изменить значение перечисления: дочернее перечисление id={child_enum_id} не найдено"
                )
            if enum_id == child_enum_id:
                raise TreeError("Нельзя добавить перечисление внутрь самого себя")
            if await _enumeration_child_item_exists(
                session,
                enum_id=enum_id,
                child_enum_id=child_enum_id,
                exclude_id=value_id,
            ):
                raise TreeError(
                    f"Нельзя изменить значение перечисления: enum id={child_enum_id} уже добавлен в перечисление id={enum_id}"
                )
            if await _enumeration_contains_child(
                session,
                enum_id=child_enum_id,
                target_enum_id=enum_id,
            ):
                raise TreeError("Нельзя добавить вложенное перечисление: операция создает цикл")
            values["child_enum_id"] = child_enum_id
        else:
            raise TreeError("Нельзя изменить значение перечисления: неизвестный item_type")

        await session.execute(
            update(enumeration_values_table)
            .where(enumeration_values_table.c.id == value_id)
            .values(**values)
        )
        await session.commit()
        return await get_enumeration_value(value_id)


async def delete_enumeration_value(value_id: int) -> None:
    async with get_session_factory()() as session:
        enumeration_value = await _get_enumeration_value_row(session, value_id)
        if enumeration_value is None:
            raise TreeError(f"Нельзя удалить значение перечисления: id={value_id} не найдено")

        used_product_value_id = await session.scalar(
            select(product_parameter_values_table.c.id).where(
                product_parameter_values_table.c.enum_value_id == value_id
            )
        )
        if used_product_value_id is not None:
            raise TreeError("Нельзя удалить значение перечисления: оно используется в параметрах изделий")

        await session.execute(
            delete(enumeration_values_table).where(enumeration_values_table.c.id == value_id)
        )
        await session.commit()
