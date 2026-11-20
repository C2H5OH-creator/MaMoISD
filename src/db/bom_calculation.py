"""CALC_BOM: сводные нормы листовых компонентов и услуг."""
from decimal import Decimal

from sqlalchemy import text

from src.db.bom_queries import BOM_TREE_CTE
from src.db.engine import get_session_factory
from src.db.errors import TreeError

CALCULATE_BOM_RESULT_SQL = """
    , selected_leaves AS (
        SELECT * FROM augmented
        WHERE is_leaf AND (CAST(:category_id AS integer) IS NULL OR :category_id = ANY(category_path))
    ), unit_conflicts AS (
        SELECT product_id FROM selected_leaves
        GROUP BY product_id HAVING count(DISTINCT unit_id) > 1
    ), grouped AS (
        SELECT product_id, product_name, designation, category_id, product_kind, unit_id,
               unit_full_name, unit_short_name, unit_description, price,
               coalesce(array_agg(DISTINCT component_version_id ORDER BY component_version_id)
                   FILTER (WHERE component_version_id IS NOT NULL), ARRAY[]::integer[]) AS component_version_ids,
               sum(calculated_quantity) AS quantity,
               sum(calculated_quantity * price) AS line_cost
        FROM selected_leaves
        GROUP BY product_id, product_name, designation, category_id, product_kind, unit_id,
                 unit_full_name, unit_short_name, unit_description, price
    ), totals AS (
        SELECT coalesce(sum(line_cost) FILTER (WHERE product_kind <> 'service'), 0::numeric) AS components_cost,
               coalesce(sum(line_cost) FILTER (WHERE product_kind = 'service'), 0::numeric) AS services_cost,
               coalesce(sum(line_cost), 0::numeric) AS total_cost
        FROM grouped
    )
    SELECT p.id AS root_product_id, v.id AS root_version_id, g.*,
           totals.components_cost, totals.services_cost, totals.total_cost,
           (CAST(:category_id AS integer) IS NULL OR EXISTS (
               SELECT 1 FROM categories WHERE id = :category_id
           )) AS category_exists,
           (SELECT product_id FROM unit_conflicts ORDER BY product_id LIMIT 1) AS conflicting_product_id
    FROM selected_product p
    LEFT JOIN selected_version v ON true
    LEFT JOIN grouped g ON true
    CROSS JOIN totals
    ORDER BY lower(btrim(g.product_name)), g.product_id, g.unit_id
"""

_CALCULATE_BOM_SQL = text(BOM_TREE_CTE + CALCULATE_BOM_RESULT_SQL)


async def calculate_bom(product_id: int, *, production_quantity: Decimal,
                        version_id: int | None = None, category_id: int | None = None) -> dict[str, object]:
    async with get_session_factory()() as session:
        rows = (await session.execute(_CALCULATE_BOM_SQL, {
            "product_id": product_id, "version_id": version_id,
            "production_quantity": production_quantity, "category_id": category_id,
        })).mappings().all()
    return bom_calculation_from_rows(rows, product_id, production_quantity=production_quantity, version_id=version_id, category_id=category_id)


def bom_calculation_from_rows(rows, product_id: int, *, production_quantity: Decimal, version_id: int | None = None, category_id: int | None = None) -> dict[str, object]:
    if not rows:
        raise TreeError(f"Изделие с id={product_id} не найдено")
    first = rows[0]
    if version_id is not None and first["root_version_id"] is None:
        raise TreeError(f"Версия с id={version_id} для изделия с id={product_id} не найдена")
    if not first["category_exists"]:
        raise TreeError(f"Категория с id={category_id} не найдена")
    if first["conflicting_product_id"] is not None:
        raise TreeError(
            f"Нельзя суммировать компонент id={first['conflicting_product_id']}: "
            "используются разные единицы измерения. Автоматический пересчёт единиц не поддерживается"
        )
    items = []
    for row in rows:
        if row["product_id"] is None:
            continue
        items.append({
            "product": {"id": row["product_id"], "name": row["product_name"],
                        "designation": row["designation"], "category_id": row["category_id"],
                        "product_kind": row["product_kind"]},
            "component_version_ids": row["component_version_ids"],
            "unit": {"id": row["unit_id"], "full_name": row["unit_full_name"],
                     "short_name": row["unit_short_name"], "description": row["unit_description"]},
            "quantity": row["quantity"], "unit_price": row["price"], "line_cost": row["line_cost"],
            "is_stock_item": row["product_kind"] != "service",
        })
    return {"product_id": product_id, "version_id": first["root_version_id"],
            "production_quantity": production_quantity, "category_id": category_id, "items": items,
            **{key: first[key] for key in ("components_cost", "services_cost", "total_cost")}}
