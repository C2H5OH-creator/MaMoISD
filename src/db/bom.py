"""Версии, прямой состав и атомарная история спецификаций."""
from collections.abc import Mapping

from sqlalchemy import delete, func, insert, select, text, update
from sqlalchemy.engine import RowMapping
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.engine import get_session_factory
from src.db.errors import TreeError
from src.db.schema import (
    bom_items_table, measurement_units_table, products_table,
    product_versions_table, specification_changes_table,
)


async def _lock(session: AsyncSession) -> None:
    # Блокируем до чтения, в том числе перед вычислением номера версии.
    await session.execute(text("SELECT mispris_lock_catalog()"))


async def _version(session: AsyncSession, version_id: int, *, editable: bool = False) -> RowMapping:
    row = (await session.execute(select(product_versions_table).where(
        product_versions_table.c.id == version_id,
    ))).mappings().one_or_none()
    if row is None:
        raise TreeError(f"Версия с id={version_id} не найдена")
    if editable and row["status"] != "draft":
        raise TreeError("Нельзя изменять состав утверждённой версии")
    return row


async def _validate_item(session: AsyncSession, parent, item: dict[str, object]) -> None:
    component = await _version(session, int(item["component_version_id"]))
    if component["product_id"] == parent["product_id"]:
        raise TreeError("Спецификация не может включать само изделие, в том числе другую его версию")
    if await session.scalar(select(measurement_units_table.c.id).where(
        measurement_units_table.c.id == item["unit_id"],
    )) is None:
        raise TreeError(f"Единица измерения с id={item['unit_id']} не найдена")
    # Происхождение не назначается вручную: его будет устанавливать CREATE_MODIFICATION.
    if item.get("is_base"):
        raise TreeError("Признак базовой позиции задаётся только при создании модификации")


def _snapshot(item: Mapping[str, object]) -> dict[str, object]:
    fields = ("component_version_id", "unit_id", "position", "is_base")
    return {**{key: item[key] for key in fields},
            "quantity": str(item["quantity"]), "for_quantity": str(item["for_quantity"])}


async def _record_change(session: AsyncSession, version_id: int, reason: str,
                         description: str, operations: list[dict[str, object]]) -> None:
    await session.execute(insert(specification_changes_table).values(
        product_version_id=version_id, reason=reason, description=description, operations=operations,
    ))


async def create_product_version(*, product_id: int, items: list[dict[str, object]],
                                 reason: str, base_version_id: int | None = None) -> dict[str, object]:
    async with get_session_factory()() as session:
        await _lock(session)
        if await session.scalar(select(products_table.c.id).where(products_table.c.id == product_id)) is None:
            raise TreeError(f"Изделие с id={product_id} не найдено")
        if base_version_id is not None:
            raise TreeError("Создание модификаций будет доступно на отдельном этапе")
        number = (await session.scalar(select(func.max(product_versions_table.c.version_number)).where(
            product_versions_table.c.product_id == product_id,
        )) or 0) + 1
        row = (await session.execute(insert(product_versions_table).values(
            product_id=product_id, version_number=number,
        ).returning(product_versions_table))).mappings().one()
        operations = []
        for item in items:
            await _validate_item(session, row, item)
            await session.execute(insert(bom_items_table).values(parent_version_id=row["id"], **item))
            operations.append({"operation": "add", "after": _snapshot(item)})
        if operations:
            await _record_change(session, row["id"], reason, "Создана начальная спецификация", operations)
        result = dict(row)
        await session.commit()
        return result


async def get_product_version(version_id: int) -> dict[str, object]:
    async with get_session_factory()() as session:
        return dict(await _version(session, version_id))


async def list_product_versions(product_id: int) -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        if await session.scalar(select(products_table.c.id).where(products_table.c.id == product_id)) is None:
            raise TreeError(f"Изделие с id={product_id} не найдено")
        rows = await session.execute(select(product_versions_table).where(
            product_versions_table.c.product_id == product_id,
        ).order_by(product_versions_table.c.version_number))
        return [dict(row) for row in rows.mappings()]


async def list_bom_items(version_id: int) -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        await _version(session, version_id)
        rows = await session.execute(select(bom_items_table).where(
            bom_items_table.c.parent_version_id == version_id,
        ).order_by(bom_items_table.c.position, bom_items_table.c.id))
        return [dict(row) for row in rows.mappings()]


async def list_specification_changes(version_id: int) -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        await _version(session, version_id)
        rows = await session.execute(select(specification_changes_table).where(
            specification_changes_table.c.product_version_id == version_id,
        ).order_by(specification_changes_table.c.created_at, specification_changes_table.c.id))
        return [dict(row) for row in rows.mappings()]


async def create_bom_item(*, parent_version_id: int, item: dict[str, object], reason: str) -> dict[str, object]:
    async with get_session_factory()() as session:
        await _lock(session)
        parent = await _version(session, parent_version_id, editable=True)
        await _validate_item(session, parent, item)
        row = (await session.execute(insert(bom_items_table).values(
            parent_version_id=parent_version_id, **item,
        ).returning(bom_items_table))).mappings().one()
        await _record_change(session, parent_version_id, reason, "Добавлена позиция спецификации",
                             [{"operation": "add", "after": _snapshot(row)}])
        result = dict(row)
        await session.commit()
        return result


async def _item(session: AsyncSession, item_id: int) -> RowMapping:
    row = (await session.execute(select(bom_items_table).where(
        bom_items_table.c.id == item_id,
    ))).mappings().one_or_none()
    if row is None:
        raise TreeError(f"Позиция спецификации с id={item_id} не найдена")
    return row


async def update_bom_item(item_id: int, *, item: dict[str, object], reason: str) -> dict[str, object]:
    async with get_session_factory()() as session:
        await _lock(session)
        before = await _item(session, item_id)
        parent = await _version(session, before["parent_version_id"], editable=True)
        await _validate_item(session, parent, item)
        row = (await session.execute(update(bom_items_table).where(bom_items_table.c.id == item_id)
                                     .values(**item).returning(bom_items_table))).mappings().one()
        if _snapshot(before) != _snapshot(row):
            operation = "replace" if before["component_version_id"] != row["component_version_id"] else "change_quantity"
            await _record_change(session, parent["id"], reason, "Изменена позиция спецификации",
                                 [{"operation": operation, "before": _snapshot(before), "after": _snapshot(row)}])
        result = dict(row)
        await session.commit()
        return result


async def delete_bom_item(item_id: int, *, reason: str) -> None:
    async with get_session_factory()() as session:
        await _lock(session)
        before = await _item(session, item_id)
        await _version(session, before["parent_version_id"], editable=True)
        await session.execute(delete(bom_items_table).where(bom_items_table.c.id == item_id))
        await _record_change(session, before["parent_version_id"], reason, "Удалена позиция спецификации",
                             [{"operation": "remove", "before": _snapshot(before)}])
        await session.commit()


# UNION ALL сохраняет вхождения одного компонента на независимых ветвях.
# Всё чтение, включая выбор версии и цены, выполняется в одном снимке PostgreSQL.
_FIND_BOM_SQL = text("""
    WITH RECURSIVE selected_product AS (
        SELECT id FROM products WHERE id = :product_id
    ), selected_version AS (
        SELECT v.id FROM product_versions v
        JOIN selected_product p ON p.id = v.product_id
        WHERE CAST(:version_id AS integer) IS NULL OR v.id = :version_id
        ORDER BY (v.status = 'approved') DESC, v.version_number DESC
        LIMIT 1
    ), tree AS (
        SELECT b.*, 1 AS level, ARRAY[b.id] AS path,
               ARRAY[b.parent_version_id, b.component_version_id] AS version_path,
               ARRAY[b.position, b.id] AS sort_path,
               b.quantity / b.for_quantity AS calculated_quantity
        FROM bom_items b JOIN selected_version v ON v.id = b.parent_version_id
        UNION ALL
        SELECT b.*, t.level + 1, t.path || b.id,
               t.version_path || b.component_version_id,
               t.sort_path || ARRAY[b.position, b.id],
               t.calculated_quantity * (b.quantity / b.for_quantity)
        FROM tree t JOIN bom_items b ON b.parent_version_id = t.component_version_id
    ), priced AS (
        SELECT t.*, p.id AS product_id, p.name AS product_name, p.category_id, p.product_kind,
               p.price, 'PRD-' || p.id::text AS designation,
               u.full_name AS unit_full_name, u.short_name AS unit_short_name,
               u.description AS unit_description,
               NOT EXISTS (SELECT 1 FROM bom_items b WHERE b.parent_version_id = t.component_version_id) AS is_leaf
        FROM tree t JOIN product_versions v ON v.id = t.component_version_id
        JOIN products p ON p.id = v.product_id
        JOIN measurement_units u ON u.id = t.unit_id
    ), costs AS (
        SELECT t.*, (
            SELECT sum(leaf.calculated_quantity * leaf.price)
            FROM priced leaf
            WHERE leaf.is_leaf AND leaf.path[1:cardinality(t.path)] = t.path
        ) AS line_cost
        FROM priced t
    )
    SELECT p.id AS root_product_id, v.id AS root_version_id, c.*,
           c.line_cost / c.calculated_quantity AS unit_price
    FROM selected_product p
    LEFT JOIN selected_version v ON true
    LEFT JOIN costs c ON true
    ORDER BY c.sort_path
""")


async def find_bom(product_id: int, *, version_id: int | None = None) -> list[dict[str, object]]:
    """FIND_BOM: плоское дерево на одну единицу корневого изделия, в порядке обхода."""
    async with get_session_factory()() as session:
        rows = (await session.execute(_FIND_BOM_SQL, {
            "product_id": product_id, "version_id": version_id,
        })).mappings().all()
    if not rows:
        raise TreeError(f"Изделие с id={product_id} не найдено")
    if version_id is not None and rows[0]["root_version_id"] is None:
        raise TreeError(f"Версия с id={version_id} для изделия с id={product_id} не найдена")
    result = []
    for row in rows:
        if row["id"] is None:
            continue
        item = {key: row[key] for key in (
            "id", "parent_version_id", "component_version_id", "quantity", "for_quantity",
            "unit_id", "position", "is_base", "root_version_id", "level", "path", "version_path",
            "calculated_quantity", "unit_price", "line_cost", "is_leaf",
        )}
        item["product"] = {"id": row["product_id"], "name": row["product_name"],
                           "designation": row["designation"], "category_id": row["category_id"],
                           "product_kind": row["product_kind"]}
        item["unit"] = {"id": row["unit_id"], "full_name": row["unit_full_name"],
                        "short_name": row["unit_short_name"], "description": row["unit_description"]}
        result.append(item)
    return result
