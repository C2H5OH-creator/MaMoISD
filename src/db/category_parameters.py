from decimal import Decimal

from sqlalchemy import delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.engine import get_session_factory
from src.db.errors import TreeError
from src.db.helpers import (
    _get_category_parameter_row,
    _get_category_row,
    _get_parameter_row,
    _row_to_category_parameter_dict,
    _validate_numeric_bounds,
)
from src.db.schema import (
    categories_table,
    category_parameters_table,
    parameters_table,
    product_parameter_values_table,
)


async def _category_parameter_exists(
    session: AsyncSession,
    *,
    category_id: int,
    parameter_id: int,
    exclude_id: int | None = None,
) -> bool:
    stmt = select(category_parameters_table.c.id).where(
        category_parameters_table.c.category_id == category_id,
        category_parameters_table.c.parameter_id == parameter_id,
    )
    if exclude_id is not None:
        stmt = stmt.where(category_parameters_table.c.id != exclude_id)
    return await session.scalar(stmt) is not None


async def assign_parameter_to_category(
    *,
    category_id: int,
    parameter_id: int,
    priority: int,
    is_required: bool,
    is_inherited: bool = False,
    source_category_id: int | None = None,
    min_value: Decimal | None = None,
    max_value: Decimal | None = None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        category = await _get_category_row(session, category_id)
        if category is None:
            raise TreeError(f"Категория с id={category_id} не найдена")
        parameter = await _get_parameter_row(session, parameter_id)
        if parameter is None:
            raise TreeError(f"Параметр с id={parameter_id} не найден")
        if await _category_parameter_exists(
            session,
            category_id=category_id,
            parameter_id=parameter_id,
        ):
            raise TreeError("Параметр уже назначен этой категории")

        if source_category_id is not None:
            source_category = await _get_category_row(session, source_category_id)
            if source_category is None:
                raise TreeError(f"Категория-источник с id={source_category_id} не найдена")

        _validate_numeric_bounds(
            parameter_type=str(parameter["parameter_type"]),
            min_value=min_value,
            max_value=max_value,
        )

        result = await session.execute(
            insert(category_parameters_table)
            .values(
                category_id=category_id,
                parameter_id=parameter_id,
                priority=priority,
                is_required=1 if is_required else 0,
                is_inherited=1 if is_inherited else 0,
                source_category_id=source_category_id,
                min_value=min_value,
                max_value=max_value,
            )
            .returning(category_parameters_table)
        )
        descendants = await _list_category_descendant_ids(session, category_id)
        for descendant_id in descendants:
            if await _category_parameter_exists(
                session,
                category_id=descendant_id,
                parameter_id=parameter_id,
            ):
                continue
            await session.execute(
                insert(category_parameters_table).values(
                    category_id=descendant_id,
                    parameter_id=parameter_id,
                    priority=priority,
                    is_required=1 if is_required else 0,
                    is_inherited=1,
                    source_category_id=category_id,
                    min_value=min_value,
                    max_value=max_value,
                )
            )
        await session.commit()
        return _row_to_category_parameter_dict(result.mappings().one())


async def list_category_parameters(category_id: int) -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        category = await _get_category_row(session, category_id)
        if category is None:
            raise TreeError(f"Категория с id={category_id} не найдена")

        result = await session.execute(
            select(
                category_parameters_table,
                parameters_table.c.code,
                parameters_table.c.name,
                parameters_table.c.description,
                parameters_table.c.parameter_type,
                parameters_table.c.unit_id,
                parameters_table.c.enum_id,
            )
            .join(parameters_table, parameters_table.c.id == category_parameters_table.c.parameter_id)
            .where(category_parameters_table.c.category_id == category_id)
            .order_by(category_parameters_table.c.priority, parameters_table.c.code)
        )
        return [_row_to_category_parameter_dict(row) for row in result.mappings().all()]


async def update_category_parameter(
    category_parameter_id: int,
    *,
    priority: int,
    is_required: bool,
    min_value: Decimal | None,
    max_value: Decimal | None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        category_parameter = await _get_category_parameter_row(session, category_parameter_id)
        if category_parameter is None:
            raise TreeError(
                f"Назначение параметра категории с id={category_parameter_id} не найдено"
            )
        parameter = await _get_parameter_row(session, int(category_parameter["parameter_id"]))
        if parameter is None:
            raise TreeError("Связанный параметр не найден")

        _validate_numeric_bounds(
            parameter_type=str(parameter["parameter_type"]),
            min_value=min_value,
            max_value=max_value,
        )

        result = await session.execute(
            update(category_parameters_table)
            .where(category_parameters_table.c.id == category_parameter_id)
            .values(
                priority=priority,
                is_required=1 if is_required else 0,
                min_value=min_value,
                max_value=max_value,
            )
            .returning(category_parameters_table)
        )
        await session.commit()
        return _row_to_category_parameter_dict(result.mappings().one())


async def remove_parameter_from_category(category_parameter_id: int) -> None:
    async with get_session_factory()() as session:
        category_parameter = await _get_category_parameter_row(session, category_parameter_id)
        if category_parameter is None:
            raise TreeError(
                f"Назначение параметра категории с id={category_parameter_id} не найдено"
            )
        used_value_id = await session.scalar(
            select(product_parameter_values_table.c.id).where(
                product_parameter_values_table.c.parameter_id == int(category_parameter["parameter_id"])
            )
        )
        if used_value_id is not None:
            raise TreeError("Нельзя удалить параметр из категории: по нему уже есть значения изделий")
        await session.execute(
            delete(category_parameters_table).where(
                category_parameters_table.c.id == category_parameter_id
            )
        )
        await session.commit()


async def copy_category_parameters(category_id: int) -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        category = await _get_category_row(session, category_id)
        if category is None:
            raise TreeError(f"Категория с id={category_id} не найдена")
        parent_id = category["parent_id"]
        if parent_id is None:
            raise TreeError("У корневой категории нет родителя для копирования параметров")

        parent_parameters = await session.execute(
            select(category_parameters_table).where(
                category_parameters_table.c.category_id == int(parent_id)
            )
        )
        for parent_parameter in parent_parameters.mappings().all():
            parameter_id = int(parent_parameter["parameter_id"])
            if await _category_parameter_exists(
                session,
                category_id=category_id,
                parameter_id=parameter_id,
            ):
                continue
            await session.execute(
                insert(category_parameters_table).values(
                    category_id=category_id,
                    parameter_id=parameter_id,
                    priority=int(parent_parameter["priority"]),
                    is_required=int(parent_parameter["is_required"]),
                    is_inherited=1,
                    source_category_id=int(parent_id),
                    min_value=parent_parameter["min_value"],
                    max_value=parent_parameter["max_value"],
                )
            )
        await session.commit()

    return await list_category_parameters(category_id)


async def _list_category_descendant_ids(
    session: AsyncSession,
    category_id: int,
) -> list[int]:
    descendants: list[int] = []
    pending = [category_id]
    while pending:
        current_id = pending.pop(0)
        result = await session.execute(
            select(categories_table.c.id).where(categories_table.c.parent_id == current_id)
        )
        child_ids = [int(row[0]) for row in result.all()]
        descendants.extend(child_ids)
        pending.extend(child_ids)
    return descendants
