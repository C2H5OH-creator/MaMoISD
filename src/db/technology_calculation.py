"""FIND_TM, MR_Q, SUM_MR, TR_TO и калькуляция маршрутной технологии.

Процедуры задания реализованы функциями слоя БД поверх общего CTE дерева BOM
(technology_queries); хранимые процедуры PostgreSQL не используются.
"""
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select

from src.db.engine import get_session_factory
from src.db.errors import TreeError
from src.db.schema import (
    measurement_units_table,
    profession_rates_table,
    products_table,
    route_operations_table,
)
from src.db.technology_queries import (
    final_operations,
    get_technology_tree,
    load_effective_route,
    walk_materials,
)

_MONEY_QUANT = Decimal("0.01")


def _validate_quantity(production_quantity: Decimal) -> None:
    if not production_quantity.is_finite() or production_quantity <= 0:
        raise TreeError("Количество выпуска должно быть положительным")


def _money(value: Decimal) -> Decimal:
    return value.quantize(_MONEY_QUANT, rounding=ROUND_HALF_UP)


async def _route_nodes(product_id: int, *, production_quantity: Decimal,
                       version_id: int | None, require_root_route: bool):
    """Узлы дерева (корень + компоненты) с эффективными маршрутами, кэшированными по изделию."""
    tree = await get_technology_tree(
        product_id, production_quantity=production_quantity, version_id=version_id,
    )
    root_node = {
        "level": 0, "path": [], "version_path": [tree["version_id"]] if tree["version_id"] else [],
        "product_id": tree["product_id"], "product_name": tree["root_product_name"],
        "calculated_quantity": production_quantity, "is_leaf": not tree["nodes"], "is_root": True,
    }
    routes: dict[int, dict[str, object] | None] = {}

    async def route_for(node: dict[str, object]):
        key = node["product_id"]
        if key not in routes:
            routes[key] = await load_effective_route(key)
        if routes[key] is None and node.get("is_root") and require_root_route:
            raise TreeError(f"Маршрут для изделия «{node['product_name']}» не задан")
        return routes[key]

    nodes = [(root_node, await route_for(root_node))]
    for node in tree["nodes"]:
        nodes.append((node, await route_for(node)))
    return tree, nodes


async def find_technology_route(product_id: int, *, production_quantity: Decimal,
                                version_id: int | None = None) -> dict[str, object]:
    """FIND_TM: строки маршрута на всю глубину вложенности дерева BOM."""
    _validate_quantity(production_quantity)
    tree, nodes = await _route_nodes(
        product_id, production_quantity=production_quantity, version_id=version_id,
        require_root_route=False,
    )
    output = []
    for node, route in nodes:
        entry = {
            "level": node["level"], "path": node["path"], "version_path": node["version_path"],
            "product": {"id": node["product_id"], "name": node["product_name"]},
            "quantity": node["calculated_quantity"], "is_leaf": node["is_leaf"],
        }
        if route is None:
            entry.update({"has_route": False, "note": "Маршрут не задан", "operations": []})
        else:
            entry.update({
                "has_route": True, "note": None, "operations": route["operations"],
                "typical_process_id": route.get("typical_process_id"),
            })
        output.append(entry)
    return {
        "product_id": product_id, "version_id": tree["version_id"],
        "production_quantity": production_quantity, "nodes": output,
    }


async def operation_materials(operation_id: int, *, production_quantity: Decimal) -> dict[str, object]:
    """MR_Q: нормы материалов операции — обход графа входных ресурсов от заданной операции."""
    _validate_quantity(production_quantity)
    async with get_session_factory()() as session:
        operation = (await session.execute(
            select(route_operations_table.c.id, route_operations_table.c.kind,
                   route_operations_table.c.product_id,
                   route_operations_table.c.resource_product_id).where(
                route_operations_table.c.id == operation_id)
        )).mappings().first()
        if operation is None:
            raise TreeError(f"Операция маршрута с id={operation_id} не найдена")
        if operation["kind"] == "purchase":
            collected = [(operation["resource_product_id"], production_quantity, None)]
        else:
            route = await load_effective_route(operation["product_id"])
            start = next(op for op in route["operations"] if op["id"] == operation_id)
            materials, _ = walk_materials(route["operations"], [start])
            collected = [
                (purchase["resource_product_id"],
                 (numerator * production_quantity) / denominator, unit_id)
                for purchase, numerator, denominator, unit_id in materials
            ]
        items = await _material_items(collected)
    return {"operation_id": operation_id, "production_quantity": production_quantity, "items": items}


async def _material_items(collected: list[tuple[int | None, Decimal, int | None]]) -> list[dict[str, object]]:
    product_rows = {}
    if collected:
        async with get_session_factory()() as session:
            product_rows = {
                row["id"]: row for row in (await session.execute(
                    select(products_table.c.id, products_table.c.name, products_table.c.category_id,
                           products_table.c.product_kind, products_table.c.price).where(
                        products_table.c.id.in_({item[0] for item in collected}))
                )).mappings().all()
            }
            unit_rows = {
                row["id"]: row for row in (await session.execute(
                    select(measurement_units_table).where(
                        measurement_units_table.c.id.in_({item[2] for item in collected if item[2] is not None}))
                )).mappings().all()
            }
    items = []
    for product_id, quantity, unit_id in collected:
        product = product_rows.get(product_id)
        if product is None:
            raise TreeError(f"Изделие-ресурс с id={product_id} не найдено")
        unit = unit_rows.get(unit_id)
        items.append({
            "product": {"id": product["id"], "name": product["name"],
                        "designation": f"PRD-{product['id']}", "category_id": product["category_id"],
                        "product_kind": product["product_kind"]},
            "unit": ({"id": unit["id"], "full_name": unit["full_name"],
                      "short_name": unit["short_name"], "description": unit["description"]}
                     if unit else None),
            "quantity": quantity, "unit_price": product["price"],
            "line_cost": quantity * product["price"],
        })
    return items


async def summarize_materials(product_id: int, *, production_quantity: Decimal,
                              version_id: int | None = None) -> dict[str, object]:
    """SUM_MR: сводные нормы материалов на изделие — обход от финальных операций каждого узла."""
    _validate_quantity(production_quantity)
    tree, nodes = await _route_nodes(
        product_id, production_quantity=production_quantity, version_id=version_id,
        require_root_route=True,
    )
    collected = []
    for node, route in nodes:
        if route is None:
            continue
        materials, _ = walk_materials(route["operations"], final_operations(route["operations"]))
        collected.extend(
            (purchase["resource_product_id"],
             (numerator * node["calculated_quantity"]) / denominator, unit_id)
            for purchase, numerator, denominator, unit_id in materials
        )
    units_by_product: dict[int, set[int | None]] = {}
    for resource_product_id, _, unit_id in collected:
        units_by_product.setdefault(resource_product_id, set()).add(unit_id)
    conflicting = next((pid for pid, units in units_by_product.items() if len(units) > 1), None)
    if conflicting is not None:
        async with get_session_factory()() as session:
            conflict_name = await session.scalar(
                select(products_table.c.name).where(products_table.c.id == conflicting)
            )
        raise TreeError(
            f"Нельзя суммировать материал «{conflict_name}»: используются разные единицы измерения. "
            "Автоматический пересчёт единиц не поддерживается"
        )
    grouped: dict[int, dict[str, object]] = {}
    for resource_product_id, quantity, unit_id in collected:
        group = grouped.setdefault(resource_product_id, {"quantity": Decimal("0"), "unit_id": unit_id})
        group["quantity"] += quantity
    items = await _material_items([
        (resource_product_id, group["quantity"], group["unit_id"])
        for resource_product_id, group in grouped.items()
    ])
    items.sort(key=lambda item: item["product"]["name"].lower())
    total = sum((item["line_cost"] for item in items), Decimal("0"))
    return {
        "product_id": product_id, "version_id": tree["version_id"],
        "production_quantity": production_quantity, "items": items, "total_cost": total,
    }


async def summarize_labor(product_id: int, *, production_quantity: Decimal,
                          version_id: int | None = None) -> dict[str, object]:
    """TR_TO: потребность в трудовых ресурсах; Тпз — раз на запуск узла, Тшт — на единицу.

    Труд считается по ставкам (профессия, квалификация); service_product_id услуг прайса
    в расчёт не входит, чтобы работы не учитывались дважды (CALC_BOM лабы 5 + этот расчёт).
    """
    _validate_quantity(production_quantity)
    tree, nodes = await _route_nodes(
        product_id, production_quantity=production_quantity, version_id=version_id,
        require_root_route=True,
    )
    groups: dict[tuple, dict[str, object]] = {}
    for node, route in nodes:
        if route is None:
            continue
        _, production_reached = walk_materials(
            route["operations"], final_operations(route["operations"]),
        )
        for operation in production_reached:
            minutes = (operation["setup_time"]
                       + operation["piece_time"] * node["calculated_quantity"])
            key = (operation["profession_id"], operation["qualification_id"], operation["grc_id"])
            group = groups.setdefault(key, {
                "profession_id": operation["profession_id"],
                "profession_name": operation["profession_name"],
                "qualification_id": operation["qualification_id"],
                "qualification": operation["qualification"],
                "grc_id": operation["grc_id"], "grc_name": operation["grc_name"],
                "minutes": Decimal("0"),
            })
            group["minutes"] += minutes
    async with get_session_factory()() as session:
        for group in groups.values():
            rate = await session.scalar(select(profession_rates_table.c.hourly_rate).where(
                profession_rates_table.c.profession_id == group["profession_id"],
                profession_rates_table.c.qualification_id == group["qualification_id"],
            ))
            if rate is None:
                raise TreeError(
                    f"Не задана ставка для профессии «{group['profession_name']}», "
                    f"квалификации «{group['qualification']}»"
                )
            group["hourly_rate"] = rate
    items = [{
        "profession": {"id": group["profession_id"], "name": group["profession_name"]},
        "qualification": {"id": group["qualification_id"], "value": group["qualification"]},
        "grc": {"id": group["grc_id"], "name": group["grc_name"]},
        "minutes": group["minutes"], "hours": group["minutes"] / Decimal("60"),
        "hourly_rate": group["hourly_rate"],
    } for group in groups.values()]
    items.sort(key=lambda item: (item["profession"]["name"].lower(),
                                 item["qualification"]["value"].lower(),
                                 item["grc"]["name"].lower()))
    total_minutes = sum((item["minutes"] for item in items), Decimal("0"))
    return {
        "product_id": product_id, "version_id": tree["version_id"],
        "production_quantity": production_quantity, "items": items,
        "total_minutes": total_minutes, "total_hours": total_minutes / Decimal("60"),
    }


async def calculate_cost(product_id: int, *, production_quantity: Decimal,
                         version_id: int | None = None) -> dict[str, object]:
    """Калькуляция себестоимости: материалы (SUM_MR по ценам) + труд (TR_TO в часах по ставкам)."""
    materials = await summarize_materials(
        product_id, production_quantity=production_quantity, version_id=version_id,
    )
    labor = await summarize_labor(
        product_id, production_quantity=production_quantity, version_id=version_id,
    )
    material_items = [{
        **item, "line_cost": _money(item["line_cost"]),
    } for item in materials["items"]]
    labor_items = [{
        **item, "line_cost": _money(item["hours"] * item["hourly_rate"]),
    } for item in labor["items"]]
    materials_total = sum((item["line_cost"] for item in material_items), Decimal("0"))
    labor_total = sum((item["line_cost"] for item in labor_items), Decimal("0"))
    return {
        "product_id": product_id, "version_id": materials["version_id"],
        "production_quantity": production_quantity,
        "materials": {"items": material_items, "total_cost": materials_total},
        "labor": {"items": labor_items, "total_cost": labor_total},
        "total_cost": materials_total + labor_total,
    }
