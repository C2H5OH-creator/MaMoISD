from decimal import Decimal

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.engine import get_session_factory
from src.db.errors import TreeError
from src.db.helpers import _get_category_row, _row_to_product_parameter_value_dict
from src.db.schema import (
    categories_table,
    category_parameters_table,
    parameters_table,
    product_parameter_values_table,
    products_table,
)

VALUE_FIELDS = {
    "integer": "val_int",
    "real": "val_real",
    "string": "val_str",
    "datetime": "val_datetime",
    "enum": "enum_value_id",
}
SORT_EXPRESSIONS = {
    "default": (func.lower(func.btrim(products_table.c.name)), products_table.c.id),
    "name-asc": (func.lower(func.btrim(products_table.c.name)), products_table.c.id),
    "price-asc": (products_table.c.price.asc(), products_table.c.id),
    "price-desc": (products_table.c.price.desc(), products_table.c.id),
    "quantity-desc": (products_table.c.quantity.desc(), products_table.c.id),
}


def _like_pattern(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


async def _validate_filters(
    session: AsyncSession,
    *,
    category_id: int | None,
    filters: list[dict[str, object]],
) -> dict[int, object]:
    if not filters:
        return {}
    parameter_ids = list(dict.fromkeys(int(raw_filter["parameter_id"]) for raw_filter in filters))
    result = await session.execute(
        select(parameters_table).where(parameters_table.c.id.in_(parameter_ids))
    )
    parameters_by_id = {int(row["id"]): row for row in result.mappings().all()}
    for parameter_id in parameter_ids:
        if parameter_id not in parameters_by_id:
            raise TreeError(f"Параметр с id={parameter_id} не найден")

    if category_id is not None:
        ancestors = select(
            categories_table.c.id,
            categories_table.c.parent_id,
        ).where(
            categories_table.c.id == category_id
        ).cte("search_category_ancestors", recursive=True)
        ancestors = ancestors.union(
            select(
                categories_table.c.id,
                categories_table.c.parent_id,
            ).join(
                ancestors,
                categories_table.c.id == ancestors.c.parent_id,
            )
        )
        result = await session.execute(
            select(category_parameters_table.c.parameter_id).where(
                category_parameters_table.c.category_id.in_(select(ancestors.c.id)),
                category_parameters_table.c.parameter_id.in_(parameter_ids),
            )
        )
        assigned_ids = {int(parameter_id) for parameter_id in result.scalars().all()}
        for parameter_id in parameter_ids:
            if parameter_id not in assigned_ids:
                raise TreeError(f"Параметр id={parameter_id} не назначен категории id={category_id}")

    for raw_filter in filters:
        parameter_id = int(raw_filter["parameter_id"])
        parameter = parameters_by_id[parameter_id]
        parameter_type = str(parameter["parameter_type"])
        operator = str(raw_filter.get("operator", "eq"))
        if (
            operator != "eq"
            and not (operator == "contains" and parameter_type == "string")
            and not (operator in {"gte", "lte"} and parameter_type in {"integer", "real", "datetime"})
        ):
            raise TreeError("Недопустимый оператор фильтра для типа параметра")
        value_field = VALUE_FIELDS[parameter_type]
        if raw_filter.get(value_field) is None:
            raise TreeError(f"Для параметра {parameter_type} нужно передать {value_field}")
    return parameters_by_id


def _parameter_filter_condition(raw_filter: dict[str, object], parameter_type: str):
    operator = str(raw_filter.get("operator", "eq"))
    value_field = VALUE_FIELDS[parameter_type]
    expected = raw_filter[value_field]
    value_column = product_parameter_values_table.c[value_field]
    if operator == "eq":
        comparison = value_column == expected
    elif operator == "contains":
        comparison = value_column.ilike(_like_pattern(str(expected)), escape="\\")
    elif operator == "gte":
        comparison = value_column >= expected
    else:
        comparison = value_column <= expected
    return select(1).where(
        product_parameter_values_table.c.product_id == products_table.c.id,
        product_parameter_values_table.c.parameter_id == int(raw_filter["parameter_id"]),
        comparison,
    ).exists()


def _product_dict(row, values: list[dict[str, object]]) -> dict[str, object]:
    return {
        "id": int(row["id"]),
        "name": str(row["name"]),
        "category_id": int(row["category_id"]),
        "price": row["price"],
        "status": str(row["status"]),
        "product_kind": str(row["product_kind"]),
        "quantity": int(row["quantity"]),
        "description": row["description"],
        "parameter_values": values,
    }


def _apply_sort(stmt: Select, sort: str) -> Select:
    expressions = SORT_EXPRESSIONS.get(sort)
    if expressions is None:
        raise TreeError("Недопустимая сортировка изделий")
    return stmt.order_by(*expressions)


async def search_products(
    *,
    category_id: int | None = None,
    filters: list[dict[str, object]] | None = None,
    query: str | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    in_stock_only: bool = False,
    sort: str = "default",
    limit: int = 24,
    offset: int = 0,
) -> dict[str, object]:
    filters = filters or []
    async with get_session_factory()() as session:
        if category_id is not None:
            category = await _get_category_row(session, category_id)
            if category is None:
                raise TreeError(f"Категория с id={category_id} не найдена")
        parameters_by_id = await _validate_filters(
            session,
            category_id=category_id,
            filters=filters,
        )

        conditions = []
        if category_id is not None:
            conditions.append(products_table.c.category_id == category_id)
        if query:
            pattern = _like_pattern(query)
            conditions.append(
                products_table.c.name.ilike(pattern, escape="\\")
                | products_table.c.description.ilike(pattern, escape="\\")
                | categories_table.c.name.ilike(pattern, escape="\\")
            )
        if min_price is not None:
            conditions.append(products_table.c.price >= min_price)
        if max_price is not None:
            conditions.append(products_table.c.price <= max_price)
        if in_stock_only:
            conditions.append(products_table.c.quantity > 0)

        for raw_filter in filters:
            parameter_type = str(parameters_by_id[int(raw_filter["parameter_id"])]["parameter_type"])
            conditions.append(_parameter_filter_condition(raw_filter, parameter_type))

        source = products_table.join(
            categories_table,
            categories_table.c.id == products_table.c.category_id,
        )
        total = await session.scalar(
            select(func.count()).select_from(source).where(*conditions)
        )
        statement = _apply_sort(
            select(products_table).select_from(source).where(*conditions),
            sort,
        ).limit(limit).offset(offset)
        products_result = await session.execute(statement)
        products = products_result.mappings().all()

        values_by_product: dict[int, list[dict[str, object]]] = {}
        product_ids = [int(product["id"]) for product in products]
        if product_ids:
            values_result = await session.execute(
                select(
                    product_parameter_values_table,
                    parameters_table.c.code,
                    parameters_table.c.name,
                    parameters_table.c.description,
                    parameters_table.c.parameter_type,
                    parameters_table.c.unit_id,
                    parameters_table.c.enum_id,
                )
                .join(
                    parameters_table,
                    parameters_table.c.id == product_parameter_values_table.c.parameter_id,
                )
                .where(product_parameter_values_table.c.product_id.in_(product_ids))
                .order_by(product_parameter_values_table.c.product_id, parameters_table.c.code)
            )
            for value in values_result.mappings().all():
                values_by_product.setdefault(int(value["product_id"]), []).append(
                    _row_to_product_parameter_value_dict(value)
                )

        return {
            "items": [
                _product_dict(product, values_by_product.get(int(product["id"]), []))
                for product in products
            ],
            "total": int(total or 0),
            "limit": limit,
            "offset": offset,
        }


async def list_products_by_category_with_parameters(
    category_id: int,
    *,
    limit: int = 24,
    offset: int = 0,
    sort: str = "default",
) -> dict[str, object]:
    return await search_products(category_id=category_id, limit=limit, offset=offset, sort=sort)


async def filter_products_by_parameters(
    *,
    category_id: int | None = None,
    filters: list[dict[str, object]],
    query: str | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    in_stock_only: bool = False,
    sort: str = "default",
    limit: int = 24,
    offset: int = 0,
) -> dict[str, object]:
    return await search_products(
        category_id=category_id,
        filters=filters,
        query=query,
        min_price=min_price,
        max_price=max_price,
        in_stock_only=in_stock_only,
        sort=sort,
        limit=limit,
        offset=offset,
    )
