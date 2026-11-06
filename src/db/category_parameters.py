from decimal import Decimal

from sqlalchemy import Select, delete, func, insert, literal, select, true, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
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
    products_table,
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
                is_required=is_required,
                min_value=min_value,
                max_value=max_value,
            )
            .returning(category_parameters_table)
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
                is_required=is_required,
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
            select(product_parameter_values_table.c.id)
            .join(products_table, products_table.c.id == product_parameter_values_table.c.product_id)
            .where(
                products_table.c.category_id == int(category_parameter["category_id"]),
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

        await _copy_parameter_assignments(
            session, int(parent_id), select(literal(category_id).label("id"))
        )
        await session.commit()

    return await list_category_parameters(category_id)


async def _copy_parameter_assignments(
    session: AsyncSession, source_category_id: int, targets: Select,
) -> int:
    target_categories = targets.subquery()
    source = category_parameters_table.alias("source_parameters")
    values = select(
        target_categories.c.id,
        source.c.parameter_id,
        source.c.priority,
        source.c.is_required,
        source.c.min_value,
        source.c.max_value,
    ).select_from(target_categories.join(source, true())).where(
        source.c.category_id == source_category_id
    )
    inserted = (
        pg_insert(category_parameters_table).from_select(
            ["category_id", "parameter_id", "priority", "is_required", "min_value", "max_value"],
            values,
        ).on_conflict_do_nothing(
            index_elements=["category_id", "parameter_id"]
        ).returning(category_parameters_table.c.id).cte("copied_assignments")
    )
    return int(await session.scalar(select(func.count()).select_from(inserted)))


async def copy_parameters_to_descendants(category_id: int) -> int:
    async with get_session_factory()() as session:
        if await _get_category_row(session, category_id) is None:
            raise TreeError(f"Категория с id={category_id} не найдена")
        descendants = select(categories_table.c.id).where(
            categories_table.c.parent_id == category_id
        ).cte("descendants", recursive=True)
        descendants = descendants.union(
            select(categories_table.c.id).join(
                descendants, categories_table.c.parent_id == descendants.c.id
            )
        )
        copied_count = await _copy_parameter_assignments(
            session, category_id,
            select(descendants.c.id).where(descendants.c.id != category_id),
        )
        await session.commit()
        return copied_count
