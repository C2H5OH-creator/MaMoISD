from sqlalchemy import func, select

from src.db.root import get_root_category_id
from src.db.engine import get_session_factory
from src.db.helpers import _row_to_category_dict
from src.db.schema import (
    categories_table,
    product_specifications_table,
    products_table,
    specifications_table,
)


async def get_database_summary() -> dict[str, object]:
    async with get_session_factory()() as session:
        categories_count = await session.scalar(select(func.count()).select_from(categories_table))
        products_count = await session.scalar(select(func.count()).select_from(products_table))
        specs_count = await session.scalar(select(func.count()).select_from(specifications_table))
        root_id = await get_root_category_id(session)
        return {
            "root_category_id": root_id,
            "categories_count": int(categories_count or 0),
            "products_count": int(products_count or 0),
            "specifications_count": int(specs_count or 0),
        }


async def get_tree() -> dict[str, object]:
    async with get_session_factory()() as session:
        root_id = await get_root_category_id(session)

        categories_result = await session.execute(
            select(categories_table).order_by(
                categories_table.c.parent_id.asc().nulls_first(), categories_table.c.sort_order,
                categories_table.c.name, categories_table.c.id,
            )
        )
        products_result = await session.execute(
            select(products_table).order_by(products_table.c.id)
        )
        specs_result = await session.execute(
            select(
                product_specifications_table.c.product_id,
                specifications_table.c.id,
                specifications_table.c.name,
                specifications_table.c.value,
                specifications_table.c.enum_value_id,
                specifications_table.c.unit_id,
                specifications_table.c.custom_unit_full_name,
                specifications_table.c.custom_unit_short_name,
            )
            .join(
                specifications_table,
                specifications_table.c.id == product_specifications_table.c.specification_id,
            )
            .order_by(product_specifications_table.c.product_id, specifications_table.c.id)
        )

    categories = categories_result.mappings().all()
    products = products_result.mappings().all()
    specifications = specs_result.mappings().all()

    categories_by_id: dict[int, dict[str, object]] = {}
    for row in categories:
        categories_by_id[int(row["id"])] = {
            **_row_to_category_dict(row),
            "type": "category",
            "children": [],
            "products": [],
        }

    specs_by_product: dict[int, list[dict[str, object]]] = {}
    for row in specifications:
        specs_by_product.setdefault(int(row["product_id"]), []).append(
            {
                "id": int(row["id"]),
                "name": str(row["name"]),
                "value": str(row["value"]) if row["value"] is not None else None,
                "enum_value_id": (
                    int(row["enum_value_id"]) if row["enum_value_id"] is not None else None
                ),
                "unit_id": int(row["unit_id"]) if row["unit_id"] is not None else None,
                "custom_unit_full_name": (
                    str(row["custom_unit_full_name"])
                    if row["custom_unit_full_name"] is not None
                    else None
                ),
                "custom_unit_short_name": (
                    str(row["custom_unit_short_name"])
                    if row["custom_unit_short_name"] is not None
                    else None
                ),
            }
        )

    for row in products:
        category_id = int(row["category_id"])
        category = categories_by_id.get(category_id)
        if category is None:
            continue
        category["products"].append(
            {
                "id": int(row["id"]),
                "name": str(row["name"]),
                "type": "product",
                "category_id": category_id,
                "price": str(row["price"]),
                "status": str(row["status"]),
                "quantity": int(row["quantity"]),
                "description": row["description"],
                "specifications": specs_by_product.get(int(row["id"]), []),
            }
        )

    root_node: dict[str, object] | None = None
    for category in categories_by_id.values():
        parent_id = category["parent_id"]
        if parent_id is None:
            if category["id"] == root_id:
                root_node = category
            continue
        parent = categories_by_id.get(parent_id)
        if parent is not None:
            parent["children"].append(category)

    if root_node is None:
        raise RuntimeError("Root category not found")

    return root_node
