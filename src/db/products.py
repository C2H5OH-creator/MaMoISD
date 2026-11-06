from decimal import Decimal

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.engine import get_session_factory
from src.db.errors import TreeError
from src.db.helpers import (
    _get_category_row,
    _get_product_row,
    _row_to_spec_dict,
)
from src.db.schema import product_specifications_table, products_table, specifications_table
from src.db.specifications import resolve_specification_references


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


async def create_product(
    *,
    category_id: int,
    name: str,
    price: Decimal,
    quantity: int,
    description: str | None,
    specifications: list[dict[str, object]],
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
                name=name.strip(),
                price=price,
                quantity=quantity,
                description=description.strip() if description else None,
            )
            .returning(products_table)
        )
        product_row = result.mappings().one()
        product_id = int(product_row["id"])

        resolved_specs = await resolve_specification_references(session, specifications)
        for spec in resolved_specs:
            await session.execute(
                insert(product_specifications_table).values(
                    product_id=product_id,
                    specification_id=int(spec["id"]),
                )
            )

        await session.commit()
        return await get_product(product_id)


async def list_products() -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        result = await session.execute(select(products_table).order_by(products_table.c.name))
        products = result.mappings().all()

    return [await get_product(int(product["id"])) for product in products]


async def get_product(product_id: int) -> dict[str, object]:
    async with get_session_factory()() as session:
        product = await _get_product_row(session, product_id)
        if product is None:
            raise TreeError(f"Комплектующее с id={product_id} не найдено")

        specs_result = await session.execute(
            select(specifications_table)
            .join(
                product_specifications_table,
                product_specifications_table.c.specification_id == specifications_table.c.id,
            )
            .where(product_specifications_table.c.product_id == product_id)
            .order_by(specifications_table.c.id)
        )
        return {
            "id": int(product["id"]),
            "name": str(product["name"]),
            "category_id": int(product["category_id"]),
            "price": product["price"],
            "status": str(product["status"]),
            "quantity": int(product["quantity"]),
            "description": product["description"],
            "specifications": [
                _row_to_spec_dict(row) for row in specs_result.mappings().all()
            ],
        }


async def update_product(
    product_id: int,
    *,
    name: str,
    price: Decimal,
    quantity: int,
    description: str | None,
    specifications: list[dict[str, object]],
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
                name=name.strip(),
                price=price,
                quantity=quantity,
                description=description.strip() if description else None,
            )
        )
        await session.execute(
            delete(product_specifications_table).where(
                product_specifications_table.c.product_id == product_id
            )
        )
        resolved_specs = await resolve_specification_references(session, specifications)
        for spec in resolved_specs:
            await session.execute(
                insert(product_specifications_table).values(
                    product_id=product_id,
                    specification_id=int(spec["id"]),
                )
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
