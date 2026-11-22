from decimal import Decimal

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.engine import get_session_factory
from src.db.errors import TreeError
from src.db.helpers import (
    _get_category_row,
    _get_product_row,
    _row_to_product_parameter_value_dict,
)
from src.db.product_parameters import _set_product_parameter_value
from src.db.product_search import search_products
from src.db.schema import parameters_table, product_parameter_values_table, products_table


async def _product_exists_with_name(
    session: AsyncSession,
    *,
    category_id: int,
    name: str,
    exclude_id: int | None = None,
) -> bool:
    stmt = select(products_table.c.id).where(
        products_table.c.category_id == category_id,
        func.lower(products_table.c.name) == name.lower(),
    )
    if exclude_id is not None:
        stmt = stmt.where(products_table.c.id != exclude_id)
    return await session.scalar(stmt) is not None


async def _save_product_parameter_values(
    session: AsyncSession,
    *,
    product,
    parameter_values: list[dict[str, object]],
) -> None:
    parameter_ids = [int(value["parameter_id"]) for value in parameter_values]
    delete_statement = delete(product_parameter_values_table).where(
        product_parameter_values_table.c.product_id == int(product["id"])
    )
    if parameter_ids:
        delete_statement = delete_statement.where(
            product_parameter_values_table.c.parameter_id.not_in(parameter_ids)
        )
    await session.execute(delete_statement)

    for value in parameter_values:
        await _set_product_parameter_value(
            session,
            product=product,
            parameter_id=int(value["parameter_id"]),
            val_real=value.get("val_real"),
            val_int=value.get("val_int"),
            val_str=value.get("val_str"),
            val_datetime=value.get("val_datetime"),
            enum_value_id=value.get("enum_value_id"),
        )


async def create_product(
    *,
    category_id: int,
    name: str,
    price: Decimal,
    quantity: int,
    description: str | None,
    parameter_values: list[dict[str, object]],
    product_kind: str = "component",
) -> dict[str, object]:
    async with get_session_factory()() as session:
        category = await _get_category_row(session, category_id)
        if category is None:
            raise TreeError(
                f"Нельзя создать комплектующее: категория с id={category_id} не найдена"
            )
        if await _product_exists_with_name(session, category_id=category_id, name=name):
            raise TreeError(
                f"Нельзя создать комплектующее: в категории id={category_id} уже есть товар с именем '{name}'"
            )

        result = await session.execute(
            insert(products_table)
            .values(
                category_id=category_id,
                product_kind=product_kind,
                name=name.strip(),
                price=price,
                quantity=quantity,
                description=description.strip() if description else None,
            )
            .returning(products_table)
        )
        product = result.mappings().one()
        await _save_product_parameter_values(
            session,
            product=product,
            parameter_values=parameter_values,
        )
        product_id = int(product["id"])
        await session.commit()
        return await get_product(product_id)


async def list_products(
    *,
    limit: int = 24,
    offset: int = 0,
    sort: str = "default",
) -> dict[str, object]:
    return await search_products(limit=limit, offset=offset, sort=sort)


async def get_product(product_id: int) -> dict[str, object]:
    async with get_session_factory()() as session:
        product = await _get_product_row(session, product_id)
        if product is None:
            raise TreeError(f"Комплектующее с id={product_id} не найдено")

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
            .where(product_parameter_values_table.c.product_id == product_id)
            .order_by(parameters_table.c.code)
        )
        return {
            "id": int(product["id"]),
            "name": str(product["name"]),
            "category_id": int(product["category_id"]),
            "price": product["price"],
            "status": str(product["status"]),
            "product_kind": str(product["product_kind"]),
            "quantity": int(product["quantity"]),
            "typical_process_id": product["typical_process_id"],
            "description": product["description"],
            "parameter_values": [
                _row_to_product_parameter_value_dict(row)
                for row in values_result.mappings().all()
            ],
        }


async def update_product(
    product_id: int,
    *,
    name: str,
    price: Decimal,
    quantity: int,
    description: str | None,
    parameter_values: list[dict[str, object]],
    product_kind: str | None = None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        product = await _get_product_row(session, product_id)
        if product is None:
            raise TreeError(f"Нельзя изменить комплектующее: товар с id={product_id} не найден")

        if await _product_exists_with_name(
            session,
            category_id=int(product["category_id"]),
            name=name,
            exclude_id=product_id,
        ):
            raise TreeError(
                f"Нельзя изменить комплектующее: в этой категории уже есть товар с именем '{name}'"
            )

        await session.execute(
            update(products_table)
            .where(products_table.c.id == product_id)
            .values(
                product_kind=product_kind if product_kind is not None else product["product_kind"],
                name=name.strip(),
                price=price,
                quantity=quantity,
                description=description.strip() if description else None,
            )
        )
        await _save_product_parameter_values(
            session,
            product=product,
            parameter_values=parameter_values,
        )
        await session.commit()
        return await get_product(product_id)


async def move_product(product_id: int, new_category_id: int) -> dict[str, object]:
    async with get_session_factory()() as session:
        product = await _get_product_row(session, product_id)
        if product is None:
            raise TreeError(
                f"Нельзя переместить комплектующее: товар с id={product_id} не найден"
            )

        category = await _get_category_row(session, new_category_id)
        if category is None:
            raise TreeError(
                f"Нельзя переместить комплектующее: категория с id={new_category_id} не найдена"
            )

        if await _product_exists_with_name(
            session,
            category_id=new_category_id,
            name=str(product["name"]),
            exclude_id=product_id,
        ):
            raise TreeError(
                f"Нельзя переместить комплектующее: в целевой категории уже есть товар с именем '{product['name']}'"
            )

        await session.execute(
            update(products_table)
            .where(products_table.c.id == product_id)
            .values(category_id=new_category_id)
        )
        await session.commit()
        return await get_product(product_id)


async def delete_product(product_id: int) -> None:
    async with get_session_factory()() as session:
        product = await _get_product_row(session, product_id)
        if product is None:
            raise TreeError(
                f"Нельзя удалить комплектующее: товар с id={product_id} не найден"
            )
        await session.execute(delete(products_table).where(products_table.c.id == product_id))
        await session.commit()


async def set_product_status(product_id: int, status: str) -> dict[str, object]:
    if status not in {"draft", "active"}:
        raise TreeError("Недопустимое состояние изделия")
    async with get_session_factory()() as session:
        if await _get_product_row(session, product_id) is None:
            raise TreeError(f"Изделие с id={product_id} не найдено")
        await session.execute(update(products_table).where(products_table.c.id == product_id).values(status=status))
        await session.commit()
    return await get_product(product_id)
