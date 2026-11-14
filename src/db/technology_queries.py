"""Общий CTE дерева BOM и эффективные маршруты для расчётов маршрутной технологии."""
from decimal import Decimal

from sqlalchemy import select, text

from src.db.bom_queries import BOM_TREE_CTE
from src.db.engine import get_session_factory
from src.db.errors import TreeError
from src.db.schema import (
    measurement_units_table,
    operation_inputs_table,
    operation_resources_table,
    parameters_table,
    product_parameter_values_table,
    products_table,
    route_operations_table,
    typical_process_operations_table,
    typical_process_resources_table,
)
from src.db.technology import (
    _operation_input_statement,
    _operation_resource_statement,
    _route_operation_statement,
    _tp_operation_statement,
)

TECH_TREE_SQL = text(BOM_TREE_CTE + """
    SELECT p.id AS root_product_id, v.id AS root_version_id, t.*
    FROM selected_product p
    LEFT JOIN selected_version v ON true
    LEFT JOIN priced t ON true
    ORDER BY t.sort_path
""")


async def get_technology_tree(product_id: int, *, production_quantity: Decimal,
                              version_id: int | None = None) -> dict[str, object]:
    """Дерево BOM с количествами узлов; корневое изделие возвращается отдельным узлом уровня 0."""
    async with get_session_factory()() as session:
        rows = (await session.execute(TECH_TREE_SQL, {
            "product_id": product_id, "version_id": version_id,
            "production_quantity": production_quantity,
        })).mappings().all()
        if not rows:
            raise TreeError(f"Изделие с id={product_id} не найдено")
        first = rows[0]
        if version_id is not None and first["root_version_id"] is None:
            raise TreeError(f"Версия с id={version_id} для изделия с id={product_id} не найдена")
        root = (await session.execute(
            select(products_table.c.id, products_table.c.name).where(products_table.c.id == product_id)
        )).mappings().one()
    nodes = [{
        "level": row["level"], "path": list(row["path"]), "version_path": list(row["version_path"]),
        "product_id": row["product_id"], "product_name": row["product_name"],
        "calculated_quantity": row["calculated_quantity"], "is_leaf": row["is_leaf"],
    } for row in rows if row["id"] is not None]
    return {
        "product_id": root["id"], "root_product_name": root["name"],
        "version_id": first["root_version_id"], "production_quantity": production_quantity,
        "nodes": nodes,
    }


def final_operations(operations: list[dict[str, object]]) -> list[dict[str, object]]:
    """Финальные производственные операции: на них не ссылается ни один входной ресурс."""
    referenced = {inp["in_operation_id"] for op in operations for inp in op["inputs"]}
    return [op for op in operations if op["kind"] == "production" and op["id"] not in referenced]


def walk_materials(operations: list[dict[str, object]], starts: list[dict[str, object]]):
    """Обход графа входных ресурсов от заданных операций.

    Возвращает (materials, production_reached): закупные операции с коэффициентами
    накопления (числитель/знаменатель, как в CALC_BOM) и единицей нормы последнего
    ребра, а также достигнутые производственные операции без повторов. Циклы в БД
    запрещены триггером; путь в стеке — страховка обхода.
    """
    by_id = {op["id"]: op for op in operations}
    materials = []
    production_reached = []
    seen = set()
    stack = [(start, Decimal(1), Decimal(1), None, (start["id"],)) for start in starts]
    while stack:
        operation, numerator, denominator, unit_id, path = stack.pop()
        if operation["kind"] == "purchase":
            materials.append((operation, numerator, denominator, unit_id))
            continue
        if operation["id"] not in seen:
            seen.add(operation["id"])
            production_reached.append(operation)
        for inp in operation["inputs"]:
            target = by_id[inp["in_operation_id"]]
            if target["id"] in path:
                continue
            stack.append((
                target, numerator * inp["quantity"], denominator * inp["for_quantity"],
                inp["unit_id"] if target["kind"] == "purchase" else None,
                path + (target["id"],),
            ))
    return materials, production_reached


async def load_effective_route(product_id: int) -> dict[str, object] | None:
    """Эффективный маршрут изделия: собственный маршрут или раскрытый типовой техпроцесс.

    Возвращает None, если маршрут не задан. Позиции типового техпроцесса не копируются:
    виртуальные операции и нормы раскрываются на лету с подстановкой параметров изделия.
    """
    async with get_session_factory()() as session:
        product = (await session.execute(
            select(products_table).where(products_table.c.id == product_id)
        )).mappings().first()
        if product is None:
            raise TreeError(f"Изделие с id={product_id} не найдено")
        if product["typical_process_id"] is not None:
            return await _load_typical_route(session, product)
        return await _load_own_route(session, product_id)


def _group_inputs(rows) -> dict[int, list[dict[str, object]]]:
    grouped: dict[int, list[dict[str, object]]] = {}
    for row in rows:
        grouped.setdefault(row["out_operation_id"], []).append(dict(row))
    return grouped


def _group_resources(rows) -> dict[int, list[dict[str, object]]]:
    grouped: dict[int, list[dict[str, object]]] = {}
    for row in rows:
        grouped.setdefault(row["route_operation_id"], []).append(dict(row))
    return grouped


async def _load_own_route(session, product_id: int) -> dict[str, object] | None:
    operations = [dict(row) for row in (await session.execute(
        _route_operation_statement().where(
            route_operations_table.c.product_id == product_id
        ).order_by(route_operations_table.c.position, route_operations_table.c.id)
    )).mappings().all()]
    if not operations:
        return None
    operation_ids = [op["id"] for op in operations]
    inputs = _group_inputs((await session.execute(
        _operation_input_statement().where(
            operation_inputs_table.c.out_operation_id.in_(operation_ids)
        ).order_by(operation_inputs_table.c.id)
    )).mappings().all())
    resources = _group_resources((await session.execute(
        _operation_resource_statement().where(
            operation_resources_table.c.route_operation_id.in_(operation_ids)
        ).order_by(operation_resources_table.c.id)
    )).mappings().all())
    for operation in operations:
        operation["inputs"] = inputs.get(operation["id"], [])
        operation["resources"] = resources.get(operation["id"], [])
    return {"source": "own", "operations": operations}


async def _parameter_values(session, product_id: int) -> dict[int, dict[str, object]]:
    rows = (await session.execute(
        select(
            product_parameter_values_table.c.parameter_id,
            product_parameter_values_table.c.val_real,
            product_parameter_values_table.c.val_int,
        ).where(product_parameter_values_table.c.product_id == product_id)
    )).mappings().all()
    values = {}
    for row in rows:
        numeric = row["val_real"] if row["val_real"] is not None else (
            Decimal(row["val_int"]) if row["val_int"] is not None else None
        )
        values[row["parameter_id"]] = {"numeric": numeric}
    return values


def _formula_value(product_name: str, values: dict[int, dict[str, object]], codes: dict[int, str],
                   parameter_id: int | None, coefficient: Decimal, subject: str) -> Decimal:
    if coefficient == 0:
        return Decimal("0")
    if parameter_id is None:
        return Decimal("0")
    value = values.get(parameter_id)
    if value is None or value["numeric"] is None:
        raise TreeError(
            f"Для изделия «{product_name}» не задан параметр «{codes.get(parameter_id, parameter_id)}» "
            f"формулы типового техпроцесса ({subject})"
        )
    return value["numeric"]


async def _load_typical_route(session, product) -> dict[str, object]:
    typical_process_id = product["typical_process_id"]
    operations = [dict(row) for row in (await session.execute(
        _tp_operation_statement().where(
            typical_process_operations_table.c.typical_process_id == typical_process_id
        ).order_by(typical_process_operations_table.c.position, typical_process_operations_table.c.id)
    )).mappings().all()]
    resource_rows = [dict(row) for row in (await session.execute(
        select(
            typical_process_resources_table,
            measurement_units_table.c.short_name.label("unit_short_name"),
        )
        .select_from(typical_process_resources_table)
        .join(measurement_units_table, measurement_units_table.c.id == typical_process_resources_table.c.unit_id)
        .join(typical_process_operations_table,
              typical_process_operations_table.c.id == typical_process_resources_table.c.tp_operation_id)
        .where(typical_process_operations_table.c.typical_process_id == typical_process_id)
        .order_by(typical_process_resources_table.c.id)
    )).mappings().all()]
    product_names = {}
    if resource_rows:
        product_names = {
            row["id"]: row["name"] for row in (await session.execute(
                select(products_table.c.id, products_table.c.name).where(
                    products_table.c.id.in_([row["product_id"] for row in resource_rows])
                )
            )).mappings().all()
        }
    values = await _parameter_values(session, product["id"])
    formula_parameter_ids = {
        row["piece_time_parameter_id"] for row in operations if row["piece_time_parameter_id"] is not None
    } | {
        row["parameter_id"] for row in resource_rows if row["parameter_id"] is not None
    }
    codes = {
        row["id"]: row["code"] for row in (await session.execute(
            select(parameters_table.c.id, parameters_table.c.code).where(
                parameters_table.c.id.in_(formula_parameter_ids))
        )).mappings().all()
    } if formula_parameter_ids else {}
    resources_by_operation: dict[int, list[dict[str, object]]] = {}
    for row in resource_rows:
        row["product_name"] = product_names.get(row["product_id"])
        resources_by_operation.setdefault(row["tp_operation_id"], []).append(row)
    pseudo_purchases = []
    for operation in operations:
        operation["piece_time"] = operation["piece_time_base"] + operation["piece_time_coef"] * _formula_value(
            product["name"], values, codes, operation["piece_time_parameter_id"],
            operation["piece_time_coef"], "время штучное",
        )
        inputs = []
        for resource in resources_by_operation.get(operation["id"], []):
            norm = resource["quantity_base"] + resource["quantity_coef"] * _formula_value(
                product["name"], values, codes, resource["parameter_id"],
                resource["quantity_coef"], "норма расхода",
            )
            pseudo_id = f"tp-resource-{resource['id']}"
            pseudo_purchases.append({
                "id": pseudo_id, "kind": "purchase", "position": resource["id"],
                "name": resource["product_name"], "operation_class_id": None,
                "operation_class_name": None, "grc_id": None, "grc_name": None,
                "profession_id": None, "profession_name": None, "qualification_id": None,
                "qualification": None, "setup_time": None, "piece_time": None, "lead_time": None,
                "resource_product_id": resource["product_id"],
                "resource_product_name": resource["product_name"], "inputs": [], "resources": [],
            })
            inputs.append({
                "in_operation_id": pseudo_id, "in_kind": "purchase",
                "in_position": resource["id"], "in_name": resource["product_name"],
                "in_resource_product_id": resource["product_id"],
                "in_resource_product_name": resource["product_name"],
                "quantity": norm, "for_quantity": Decimal("1"), "unit_id": resource["unit_id"],
                "unit_short_name": resource["unit_short_name"],
            })
        operation["id"] = f"tp-operation-{operation['id']}"
        operation["kind"] = "production"
        operation["inputs"] = inputs
        operation["resources"] = []
    return {"source": "typical", "typical_process_id": typical_process_id,
            "operations": operations + pseudo_purchases}
