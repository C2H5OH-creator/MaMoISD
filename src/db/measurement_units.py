from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.engine import get_session_factory
from src.db.errors import TreeError
from src.db.helpers import _get_measurement_unit_row, _row_to_measurement_unit_dict
from src.db.schema import categories_table, measurement_units_table, parameters_table, specifications_table


async def _measurement_unit_exists(
    session: AsyncSession,
    *,
    full_name: str | None = None,
    short_name: str | None = None,
    exclude_id: int | None = None,
) -> bool:
    conditions = []
    if full_name is not None:
        conditions.append(func.lower(measurement_units_table.c.full_name) == full_name.lower())
    if short_name is not None:
        conditions.append(func.lower(measurement_units_table.c.short_name) == short_name.lower())
    if not conditions:
        return False

    stmt = select(measurement_units_table.c.id).where(*conditions)
    if exclude_id is not None:
        stmt = stmt.where(measurement_units_table.c.id != exclude_id)
    return await session.scalar(stmt) is not None


async def create_measurement_unit(
    *,
    full_name: str,
    short_name: str,
    description: str | None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        if await _measurement_unit_exists(session, full_name=full_name):
            raise TreeError(
                f"Нельзя создать единицу измерения: полное название '{full_name}' уже используется"
            )
        if await _measurement_unit_exists(session, short_name=short_name):
            raise TreeError(
                f"Нельзя создать единицу измерения: сокращение '{short_name}' уже используется"
            )

        result = await session.execute(
            insert(measurement_units_table)
            .values(
                full_name=full_name.strip(),
                short_name=short_name.strip(),
                description=description.strip() if description else None,
            )
            .returning(measurement_units_table)
        )
        await session.commit()
        return _row_to_measurement_unit_dict(result.mappings().one())


async def list_measurement_units() -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        result = await session.execute(
            select(measurement_units_table).order_by(
                measurement_units_table.c.full_name,
                measurement_units_table.c.id,
            )
        )
        return [_row_to_measurement_unit_dict(row) for row in result.mappings().all()]


async def get_measurement_unit(unit_id: int) -> dict[str, object]:
    async with get_session_factory()() as session:
        row = await _get_measurement_unit_row(session, unit_id)
        if row is None:
            raise TreeError(f"Единица измерения с id={unit_id} не найдена")
        return _row_to_measurement_unit_dict(row)


async def update_measurement_unit(
    unit_id: int,
    *,
    full_name: str,
    short_name: str,
    description: str | None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        unit = await _get_measurement_unit_row(session, unit_id)
        if unit is None:
            raise TreeError(f"Нельзя изменить единицу измерения: id={unit_id} не найден")
        if await _measurement_unit_exists(
            session,
            full_name=full_name,
            exclude_id=unit_id,
        ):
            raise TreeError(
                f"Нельзя изменить единицу измерения: полное название '{full_name}' уже используется"
            )
        if await _measurement_unit_exists(
            session,
            short_name=short_name,
            exclude_id=unit_id,
        ):
            raise TreeError(
                f"Нельзя изменить единицу измерения: сокращение '{short_name}' уже используется"
            )

        result = await session.execute(
            update(measurement_units_table)
            .where(measurement_units_table.c.id == unit_id)
            .values(
                full_name=full_name.strip(),
                short_name=short_name.strip(),
                description=description.strip() if description else None,
            )
            .returning(measurement_units_table)
        )
        await session.commit()
        return _row_to_measurement_unit_dict(result.mappings().one())


async def delete_measurement_unit(unit_id: int) -> None:
    async with get_session_factory()() as session:
        unit = await _get_measurement_unit_row(session, unit_id)
        if unit is None:
            raise TreeError(f"Нельзя удалить единицу измерения: id={unit_id} не найден")

        used_specification_id = await session.scalar(
            select(specifications_table.c.id).where(specifications_table.c.unit_id == unit_id)
        )
        if used_specification_id is not None:
            raise TreeError("Нельзя удалить единицу измерения: она используется в спецификациях")

        used_parameter_id = await session.scalar(
            select(parameters_table.c.id).where(parameters_table.c.unit_id == unit_id)
        )
        if used_parameter_id is not None:
            raise TreeError("Нельзя удалить единицу измерения: она используется в параметрах")

        used_category_id = await session.scalar(
            select(categories_table.c.id).where(categories_table.c.quantity_unit_id == unit_id)
        )
        if used_category_id is not None:
            raise TreeError("Нельзя удалить единицу измерения: она используется в категориях")

        await session.execute(
            delete(measurement_units_table).where(measurement_units_table.c.id == unit_id)
        )
        await session.commit()
