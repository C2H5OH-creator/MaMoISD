from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.engine import get_session_factory
from src.db.errors import TreeError
from src.db.helpers import (
    _get_enumeration_row,
    _get_measurement_unit_row,
    _get_parameter_row,
    _row_to_parameter_dict,
)
from src.db.schema import category_parameters_table, parameters_table, product_parameter_values_table


async def _parameter_exists_with_code(
    session: AsyncSession,
    *,
    code: str,
    exclude_id: int | None = None,
) -> bool:
    stmt = select(parameters_table.c.id).where(
        func.lower(parameters_table.c.code) == code.lower(),
    )
    if exclude_id is not None:
        stmt = stmt.where(parameters_table.c.id != exclude_id)
    return await session.scalar(stmt) is not None


async def _validate_parameter_references(
    session: AsyncSession,
    *,
    parameter_type: str,
    unit_id: int | None,
    enum_id: int | None,
) -> None:
    if parameter_type not in {"integer", "real", "string", "datetime", "enum"}:
        raise TreeError("Недопустимый тип параметра")

    if parameter_type == "enum":
        if enum_id is None:
            raise TreeError("Для параметра типа enum нужно указать enum_id")
        if unit_id is not None:
            raise TreeError("Для параметра типа enum нельзя указывать unit_id")
        enumeration = await _get_enumeration_row(session, enum_id)
        if enumeration is None:
            raise TreeError(f"Перечисление с id={enum_id} не найдено")
        return

    if enum_id is not None:
        raise TreeError("enum_id можно указывать только для параметра типа enum")

    if parameter_type in {"string", "datetime"} and unit_id is not None:
        raise TreeError("unit_id можно указывать только для числовых параметров")

    if unit_id is not None:
        unit = await _get_measurement_unit_row(session, unit_id)
        if unit is None:
            raise TreeError(f"Единица измерения с id={unit_id} не найдена")


async def create_parameter(
    *,
    code: str,
    name: str,
    description: str | None,
    parameter_type: str,
    unit_id: int | None,
    enum_id: int | None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        if await _parameter_exists_with_code(session, code=code):
            raise TreeError(f"Нельзя создать параметр: код '{code}' уже используется")

        await _validate_parameter_references(
            session,
            parameter_type=parameter_type,
            unit_id=unit_id,
            enum_id=enum_id,
        )

        result = await session.execute(
            insert(parameters_table)
            .values(
                code=code.strip(),
                name=name.strip(),
                description=description.strip() if description else None,
                parameter_type=parameter_type,
                unit_id=unit_id,
                enum_id=enum_id,
            )
            .returning(parameters_table)
        )
        await session.commit()
        return _row_to_parameter_dict(result.mappings().one())


async def list_parameters() -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        result = await session.execute(
            select(parameters_table).order_by(parameters_table.c.code, parameters_table.c.id)
        )
        return [_row_to_parameter_dict(row) for row in result.mappings().all()]


async def get_parameter(parameter_id: int) -> dict[str, object]:
    async with get_session_factory()() as session:
        row = await _get_parameter_row(session, parameter_id)
        if row is None:
            raise TreeError(f"Параметр с id={parameter_id} не найден")
        return _row_to_parameter_dict(row)


async def update_parameter(
    parameter_id: int,
    *,
    code: str,
    name: str,
    description: str | None,
    parameter_type: str,
    unit_id: int | None,
    enum_id: int | None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        parameter = await _get_parameter_row(session, parameter_id)
        if parameter is None:
            raise TreeError(f"Нельзя изменить параметр: id={parameter_id} не найден")

        if await _parameter_exists_with_code(
            session,
            code=code,
            exclude_id=parameter_id,
        ):
            raise TreeError(f"Нельзя изменить параметр: код '{code}' уже используется")

        await _validate_parameter_references(
            session,
            parameter_type=parameter_type,
            unit_id=unit_id,
            enum_id=enum_id,
        )

        result = await session.execute(
            update(parameters_table)
            .where(parameters_table.c.id == parameter_id)
            .values(
                code=code.strip(),
                name=name.strip(),
                description=description.strip() if description else None,
                parameter_type=parameter_type,
                unit_id=unit_id,
                enum_id=enum_id,
            )
            .returning(parameters_table)
        )
        await session.commit()
        return _row_to_parameter_dict(result.mappings().one())


async def delete_parameter(parameter_id: int) -> None:
    async with get_session_factory()() as session:
        parameter = await _get_parameter_row(session, parameter_id)
        if parameter is None:
            raise TreeError(f"Нельзя удалить параметр: id={parameter_id} не найден")

        used_category_parameter_id = await session.scalar(
            select(category_parameters_table.c.id).where(
                category_parameters_table.c.parameter_id == parameter_id
            )
        )
        if used_category_parameter_id is not None:
            raise TreeError("Нельзя удалить параметр: он назначен категориям")

        used_product_value_id = await session.scalar(
            select(product_parameter_values_table.c.id).where(
                product_parameter_values_table.c.parameter_id == parameter_id
            )
        )
        if used_product_value_id is not None:
            raise TreeError("Нельзя удалить параметр: по нему есть значения изделий")

        await session.execute(delete(parameters_table).where(parameters_table.c.id == parameter_id))
        await session.commit()
