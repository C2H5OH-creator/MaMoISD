from datetime import datetime
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.engine import get_session_factory
from src.db.errors import TreeError
from src.db.helpers import (
    _get_category_parameter_for_value,
    _get_enumeration_value_row,
    _get_parameter_row,
    _get_product_parameter_value_row,
    _get_product_row,
    _row_to_product_parameter_value_dict,
    _row_to_parameter_dict,
)
from src.db.schema import parameters_table, product_parameter_values_table


def _count_parameter_value_fields(
    *,
    val_real: Decimal | None,
    val_int: int | None,
    val_str: str | None,
    val_datetime: datetime | None,
    enum_value_id: int | None,
) -> int:
    return sum(
        value is not None
        for value in [val_real, val_int, val_str, val_datetime, enum_value_id]
    )


async def _validate_product_parameter_value(
    session: AsyncSession,
    *,
    product,
    parameter,
    category_parameter,
    val_real: Decimal | None,
    val_int: int | None,
    val_str: str | None,
    val_datetime: datetime | None,
    enum_value_id: int | None,
) -> dict[str, object]:
    if _count_parameter_value_fields(
        val_real=val_real,
        val_int=val_int,
        val_str=val_str,
        val_datetime=val_datetime,
        enum_value_id=enum_value_id,
    ) != 1:
        raise TreeError("Нужно передать ровно одно значение параметра")

    parameter_type = str(parameter["parameter_type"])
    values: dict[str, object] = {
        "val_real": None,
        "val_int": None,
        "val_str": None,
        "val_datetime": None,
        "enum_value_id": None,
    }

    if parameter_type == "integer":
        if val_int is None:
            raise TreeError("Для параметра integer нужно передать val_int")
        decimal_value = Decimal(val_int)
        min_value = category_parameter["min_value"]
        max_value = category_parameter["max_value"]
        if min_value is not None and decimal_value < min_value:
            raise TreeError("Значение параметра меньше минимально допустимого")
        if max_value is not None and decimal_value > max_value:
            raise TreeError("Значение параметра больше максимально допустимого")
        values["val_int"] = val_int
        return values

    if parameter_type == "real":
        if val_real is None:
            raise TreeError("Для параметра real нужно передать val_real")
        min_value = category_parameter["min_value"]
        max_value = category_parameter["max_value"]
        if min_value is not None and val_real < min_value:
            raise TreeError("Значение параметра меньше минимально допустимого")
        if max_value is not None and val_real > max_value:
            raise TreeError("Значение параметра больше максимально допустимого")
        values["val_real"] = val_real
        return values

    if parameter_type == "string":
        if val_str is None:
            raise TreeError("Для параметра string нужно передать val_str")
        normalized = val_str.strip()
        if not normalized:
            raise TreeError("Строковое значение параметра не должно быть пустым")
        values["val_str"] = normalized
        return values

    if parameter_type == "datetime":
        if val_datetime is None:
            raise TreeError("Для параметра datetime нужно передать val_datetime")
        values["val_datetime"] = val_datetime
        return values

    if parameter_type == "enum":
        if enum_value_id is None:
            raise TreeError("Для параметра enum нужно передать enum_value_id")
        enum_value = await _get_enumeration_value_row(session, enum_value_id)
        if enum_value is None:
            raise TreeError(f"Значение перечисления с id={enum_value_id} не найдено")
        if enum_value["item_type"] != "value":
            raise TreeError("Параметр enum должен ссылаться на конечное значение перечисления")
        if not await session.scalar(select(func.mispris_enum_contains_value(int(parameter["enum_id"]), enum_value_id))):
            raise TreeError("Значение перечисления не относится к перечислению параметра")
        values["enum_value_id"] = enum_value_id
        return values

    raise TreeError("Недопустимый тип параметра")


async def _set_product_parameter_value(
    session: AsyncSession,
    *,
    product,
    parameter_id: int,
    val_real: Decimal | None = None,
    val_int: int | None = None,
    val_str: str | None = None,
    val_datetime: datetime | None = None,
    enum_value_id: int | None = None,
) -> dict[str, object]:
    product_id = int(product["id"])
    parameter = await _get_parameter_row(session, parameter_id)
    if parameter is None:
        raise TreeError(f"Параметр с id={parameter_id} не найден")
    category_parameter = await _get_category_parameter_for_value(
        session,
        category_id=int(product["category_id"]),
        parameter_id=parameter_id,
    )
    if category_parameter is None:
        raise TreeError("Параметр не назначен категории данного изделия")

    values = await _validate_product_parameter_value(
        session,
        product=product,
        parameter=parameter,
        category_parameter=category_parameter,
        val_real=val_real,
        val_int=val_int,
        val_str=val_str,
        val_datetime=val_datetime,
        enum_value_id=enum_value_id,
    )

    result = await session.execute(
        insert(product_parameter_values_table)
        .values(product_id=product_id, parameter_id=parameter_id, **values)
        .on_conflict_do_update(index_elements=["product_id", "parameter_id"], set_=values)
        .returning(product_parameter_values_table)
    )
    payload = _row_to_product_parameter_value_dict(result.mappings().one())
    payload["parameter"] = _row_to_parameter_dict(parameter)
    return payload


async def set_product_parameter_value(
    *,
    product_id: int,
    parameter_id: int,
    val_real: Decimal | None = None,
    val_int: int | None = None,
    val_str: str | None = None,
    val_datetime: datetime | None = None,
    enum_value_id: int | None = None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        product = await _get_product_row(session, product_id)
        if product is None:
            raise TreeError(f"Комплектующее с id={product_id} не найдено")
        payload = await _set_product_parameter_value(
            session,
            product=product,
            parameter_id=parameter_id,
            val_real=val_real,
            val_int=val_int,
            val_str=val_str,
            val_datetime=val_datetime,
            enum_value_id=enum_value_id,
        )
        await session.commit()
        return payload


async def list_product_parameter_values(product_id: int) -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        product = await _get_product_row(session, product_id)
        if product is None:
            raise TreeError(f"Комплектующее с id={product_id} не найдено")

        result = await session.execute(
            select(
                product_parameter_values_table,
                parameters_table.c.code,
                parameters_table.c.name,
                parameters_table.c.description,
                parameters_table.c.parameter_type,
                parameters_table.c.unit_id,
                parameters_table.c.enum_id,
            )
            .join(parameters_table, parameters_table.c.id == product_parameter_values_table.c.parameter_id)
            .where(product_parameter_values_table.c.product_id == product_id)
            .order_by(parameters_table.c.code)
        )
        return [_row_to_product_parameter_value_dict(row) for row in result.mappings().all()]


async def delete_product_parameter_value(product_id: int, parameter_id: int) -> None:
    async with get_session_factory()() as session:
        product = await _get_product_row(session, product_id)
        if product is None:
            raise TreeError(f"Комплектующее с id={product_id} не найдено")
        parameter_value = await _get_product_parameter_value_row(
            session,
            product_id=product_id,
            parameter_id=parameter_id,
        )
        if parameter_value is None:
            raise TreeError("Значение параметра изделия не найдено")
        await session.execute(
            delete(product_parameter_values_table).where(
                product_parameter_values_table.c.id == int(parameter_value["id"])
            )
        )
        await session.commit()
