from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.errors import TreeError
from src.db.schema import (
    categories_table,
    category_parameters_table,
    enumeration_values_table,
    enumerations_table,
    measurement_units_table,
    parameters_table,
    product_parameter_values_table,
    products_table,
    specifications_table,
)


def _row_to_category_dict(row) -> dict[str, object]:
    return {
        "id": int(row.id),
        "name": str(row.name),
        "parent_id": int(row.parent_id) if row.parent_id is not None else None,
    }


def _row_to_spec_dict(row) -> dict[str, object]:
    return {
        "id": int(row.id),
        "name": str(row.name),
        "value": str(row.value) if row.value is not None else None,
        "enum_value_id": int(row.enum_value_id) if row.enum_value_id is not None else None,
        "unit_id": int(row.unit_id) if row.unit_id is not None else None,
        "custom_unit_full_name": (
            str(row.custom_unit_full_name) if row.custom_unit_full_name is not None else None
        ),
        "custom_unit_short_name": (
            str(row.custom_unit_short_name) if row.custom_unit_short_name is not None else None
        ),
    }


def _row_to_measurement_unit_dict(row) -> dict[str, object]:
    return {
        "id": int(row.id),
        "full_name": str(row.full_name),
        "short_name": str(row.short_name),
        "description": row.description,
    }


def _row_to_parameter_dict(row) -> dict[str, object]:
    return {
        "id": int(row.id),
        "code": str(row.code),
        "name": str(row.name),
        "description": row.description,
        "parameter_type": str(row.parameter_type),
        "unit_id": int(row.unit_id) if row.unit_id is not None else None,
        "enum_id": int(row.enum_id) if row.enum_id is not None else None,
    }


def _row_to_category_parameter_dict(row) -> dict[str, object]:
    parameter = None
    if "code" in row:
        parameter = {
            "id": int(row.parameter_id),
            "code": str(row.code),
            "name": str(row.name),
            "description": row.description,
            "parameter_type": str(row.parameter_type),
            "unit_id": int(row.unit_id) if row.unit_id is not None else None,
            "enum_id": int(row.enum_id) if row.enum_id is not None else None,
        }
    return {
        "id": int(row.id),
        "category_id": int(row.category_id),
        "parameter_id": int(row.parameter_id),
        "priority": int(row.priority),
        "is_required": bool(row.is_required),
        "is_inherited": bool(row.is_inherited),
        "source_category_id": (
            int(row.source_category_id) if row.source_category_id is not None else None
        ),
        "min_value": float(row.min_value) if row.min_value is not None else None,
        "max_value": float(row.max_value) if row.max_value is not None else None,
        "parameter": parameter,
    }


def _row_to_product_parameter_value_dict(row) -> dict[str, object]:
    parameter = None
    if "code" in row:
        parameter = {
            "id": int(row.parameter_id),
            "code": str(row.code),
            "name": str(row.name),
            "description": row.description,
            "parameter_type": str(row.parameter_type),
            "unit_id": int(row.unit_id) if row.unit_id is not None else None,
            "enum_id": int(row.enum_id) if row.enum_id is not None else None,
        }
    return {
        "id": int(row.id),
        "product_id": int(row.product_id),
        "parameter_id": int(row.parameter_id),
        "val_real": float(row.val_real) if row.val_real is not None else None,
        "val_int": int(row.val_int) if row.val_int is not None else None,
        "val_str": str(row.val_str) if row.val_str is not None else None,
        "val_datetime": row.val_datetime,
        "enum_value_id": int(row.enum_value_id) if row.enum_value_id is not None else None,
        "parameter": parameter,
    }


def _row_to_enumeration_dict(row) -> dict[str, object]:
    return {
        "id": int(row.id),
        "name": str(row.name),
        "description": row.description,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def _row_to_enumeration_value_dict(row) -> dict[str, object]:
    child_enum_id = int(row.child_enum_id) if row.child_enum_id is not None else None
    child_name = row["child_name"] if "child_name" in row else None
    child_description = row["child_description"] if "child_description" in row else None
    return {
        "id": int(row.id),
        "enum_id": int(row.enum_id),
        "item_type": str(row.item_type),
        "value": str(row.value) if row.value is not None else None,
        "child_enum_id": child_enum_id,
        "child_name": str(child_name) if child_name is not None else None,
        "child_description": child_description,
        "priority": int(row.priority),
        "description": row.description,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def _decimal_to_float(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.01")))


async def _get_category_row(session: AsyncSession, category_id: int):
    result = await session.execute(
        select(categories_table).where(categories_table.c.id == category_id)
    )
    return result.mappings().first()


async def _get_product_row(session: AsyncSession, product_id: int):
    result = await session.execute(
        select(products_table).where(products_table.c.id == product_id)
    )
    return result.mappings().first()


async def _get_specification_row(session: AsyncSession, specification_id: int):
    result = await session.execute(
        select(specifications_table).where(specifications_table.c.id == specification_id)
    )
    return result.mappings().first()


async def _get_measurement_unit_row(session: AsyncSession, unit_id: int):
    result = await session.execute(
        select(measurement_units_table).where(measurement_units_table.c.id == unit_id)
    )
    return result.mappings().first()


async def _get_parameter_row(session: AsyncSession, parameter_id: int):
    result = await session.execute(
        select(parameters_table).where(parameters_table.c.id == parameter_id)
    )
    return result.mappings().first()


async def _get_category_parameter_row(session: AsyncSession, category_parameter_id: int):
    result = await session.execute(
        select(category_parameters_table).where(
            category_parameters_table.c.id == category_parameter_id
        )
    )
    return result.mappings().first()


async def _get_category_parameter_for_value(
    session: AsyncSession,
    *,
    category_id: int,
    parameter_id: int,
):
    result = await session.execute(
        select(category_parameters_table).where(
            category_parameters_table.c.category_id == category_id,
            category_parameters_table.c.parameter_id == parameter_id,
        )
    )
    return result.mappings().first()


async def _get_product_parameter_value_row(
    session: AsyncSession,
    *,
    product_id: int,
    parameter_id: int,
):
    result = await session.execute(
        select(product_parameter_values_table).where(
            product_parameter_values_table.c.product_id == product_id,
            product_parameter_values_table.c.parameter_id == parameter_id,
        )
    )
    return result.mappings().first()


async def _get_enumeration_row(session: AsyncSession, enumeration_id: int):
    result = await session.execute(
        select(enumerations_table).where(enumerations_table.c.id == enumeration_id)
    )
    return result.mappings().first()


async def _get_enumeration_value_row(session: AsyncSession, value_id: int):
    result = await session.execute(
        select(enumeration_values_table).where(enumeration_values_table.c.id == value_id)
    )
    return result.mappings().first()


def _validate_numeric_bounds(
    *,
    parameter_type: str,
    min_value: Decimal | None,
    max_value: Decimal | None,
) -> None:
    if parameter_type not in {"integer", "real"} and (
        min_value is not None or max_value is not None
    ):
        raise TreeError("Ограничения min/max можно задавать только для числовых параметров")
    if min_value is not None and max_value is not None and min_value > max_value:
        raise TreeError("Минимальное значение параметра не может быть больше максимального")
