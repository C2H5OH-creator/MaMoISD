from sqlalchemy import select

from src.db.engine import get_session_factory
from src.db.errors import TreeError
from src.db.helpers import (
    _get_category_parameter_for_value,
    _get_category_row,
    _get_parameter_row,
)
from src.db.product_parameters import list_product_parameter_values
from src.db.products import get_product
from src.db.schema import products_table


async def _product_matches_parameter_filter(
    value: dict[str, object] | None,
    parameter,
    raw_filter: dict[str, object],
) -> bool:
    if value is None:
        return False

    operator = str(raw_filter.get("operator", "eq"))
    parameter_type = str(parameter["parameter_type"])

    if parameter_type == "integer":
        actual = value["val_int"]
        expected = raw_filter.get("val_int")
    elif parameter_type == "real":
        actual = value["val_real"]
        expected = raw_filter.get("val_real")
    elif parameter_type == "string":
        actual = value["val_str"]
        expected = raw_filter.get("val_str")
    elif parameter_type == "datetime":
        actual = value["val_datetime"]
        expected = raw_filter.get("val_datetime")
    elif parameter_type == "enum":
        actual = value["enum_value_id"]
        expected = raw_filter.get("enum_value_id")
    else:
        return False

    if actual is None or expected is None:
        return False

    if operator == "eq":
        return actual == expected
    if operator == "contains" and parameter_type == "string":
        return str(expected).lower() in str(actual).lower()
    if operator == "gte" and parameter_type in {"integer", "real", "datetime"}:
        return actual >= expected
    if operator == "lte" and parameter_type in {"integer", "real", "datetime"}:
        return actual <= expected
    raise TreeError("Недопустимый оператор фильтра для типа параметра")


async def list_products_by_category_with_parameters(category_id: int) -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        category = await _get_category_row(session, category_id)
        if category is None:
            raise TreeError(f"Категория с id={category_id} не найдена")

        products_result = await session.execute(
            select(products_table)
            .where(products_table.c.category_id == category_id)
            .order_by(products_table.c.name)
        )
        products = products_result.mappings().all()

    result: list[dict[str, object]] = []
    for product in products:
        product_payload = await get_product(int(product["id"]))
        product_payload["parameter_values"] = await list_product_parameter_values(int(product["id"]))
        result.append(product_payload)
    return result


async def filter_products_by_parameters(
    *,
    category_id: int,
    filters: list[dict[str, object]],
) -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        category = await _get_category_row(session, category_id)
        if category is None:
            raise TreeError(f"Категория с id={category_id} не найдена")

        parameter_ids = [int(raw_filter["parameter_id"]) for raw_filter in filters]
        parameters_by_id: dict[int, object] = {}
        for parameter_id in parameter_ids:
            parameter = await _get_parameter_row(session, parameter_id)
            if parameter is None:
                raise TreeError(f"Параметр с id={parameter_id} не найден")
            category_parameter = await _get_category_parameter_for_value(
                session,
                category_id=category_id,
                parameter_id=parameter_id,
            )
            if category_parameter is None:
                raise TreeError(f"Параметр id={parameter_id} не назначен категории id={category_id}")
            parameters_by_id[parameter_id] = parameter

    products = await list_products_by_category_with_parameters(category_id)
    filtered_products: list[dict[str, object]] = []

    for product in products:
        values_by_parameter_id = {
            int(value["parameter_id"]): value for value in product["parameter_values"]
        }
        matched = True
        for raw_filter in filters:
            parameter_id = int(raw_filter["parameter_id"])
            if not await _product_matches_parameter_filter(
                values_by_parameter_id.get(parameter_id),
                parameters_by_id[parameter_id],
                raw_filter,
            ):
                matched = False
                break
        if matched:
            filtered_products.append(product)

    return filtered_products
