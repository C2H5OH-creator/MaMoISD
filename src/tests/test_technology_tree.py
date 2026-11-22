"""FIND_TM: маршрут на всю глубину вложенности дерева BOM (этап 2)."""
from decimal import Decimal

import pytest

from src.db import TreeError
from src.db.technology import (
    create_grc,
    create_operation_class,
    create_operation_input,
    create_operation_resource,
    create_profession,
    create_route_operation,
)
from src.db.technology_calculation import find_technology_route
from src.tests.test_bom_tree import make_item, make_version


def run(client, coro):
    return client.portal.call(lambda: coro)


@pytest.fixture
def routed_tree(api, app_client, admin_headers):
    client = api.client
    context = {
        "client": client, "app_client": app_client, "admin_headers": admin_headers, "api": api,
        "grcs": {
            "Склад": run(client, create_grc(code="WH", name="Склад")),
            "Сборочный участок": run(client, create_grc(code="ASSY", name="Сборочный участок")),
        },
        "professions": {
            "Комплектовщик": run(client, create_profession(code="PICKER", name="Комплектовщик")),
            "Сборщик": run(client, create_profession(code="ASSEMBLER", name="Сборщик")),
        },
        "classes": {
            "Комплектация": run(client, create_operation_class(code="PICK", name="Комплектация")),
            "Сборка": run(client, create_operation_class(code="ASM", name="Сборка")),
        },
    }
    enumeration = api.create_enumeration("Квалификации")
    context["qualification"] = api.create_enumeration_value(enumeration["id"], value="Специалист", priority=1)
    context["pieces"] = api.create_unit("Штуки", "шт")

    goods = api.create_category("Материалы", code="GOODS")
    context["cable"] = api.create_product(goods["id"], "Кабель", price="100.00")
    context["connector"] = api.create_product(goods["id"], "Разъём", price="30.00")
    tools = api.create_category("Инструменты и оснастка", code="TOOLS")
    context["screwdriver"] = api.create_product(tools["id"], "Отвёртка", price="500.00")

    category = api.create_category("Сборка ПК", code="ASM-PC")
    node_product = api.create_product(category["id"], "Кабельный узел", price="99999")
    node_pick = run(client, create_route_operation(
        node_product["id"], position=10, name="Комплектация узла",
        kind="production", operation_class_id=context["classes"]["Комплектация"]["id"],
        grc_id=context["grcs"]["Склад"]["id"], profession_id=context["professions"]["Комплектовщик"]["id"],
        qualification_id=context["qualification"]["id"],
        setup_time=Decimal("10"), piece_time=Decimal("20"),
    ))
    node_connector = run(client, create_route_operation(
        node_product["id"], position=20, kind="purchase", resource_product_id=context["connector"]["id"],
    ))
    run(client, create_operation_input(node_pick["id"], node_connector["id"], quantity=Decimal("2"), unit_id=context["pieces"]["id"]))

    computer_product = api.create_product(category["id"], "Игровой ПК", price="999999")
    pc_pick = run(client, create_route_operation(
        computer_product["id"], position=10, name="Комплектация ПК",
        kind="production", operation_class_id=context["classes"]["Комплектация"]["id"],
        grc_id=context["grcs"]["Склад"]["id"], profession_id=context["professions"]["Комплектовщик"]["id"],
        qualification_id=context["qualification"]["id"],
        setup_time=Decimal("5"), piece_time=Decimal("10"),
    ))
    pc_assembly = run(client, create_route_operation(
        computer_product["id"], position=20, name="Сборка ПК",
        kind="production", operation_class_id=context["classes"]["Сборка"]["id"],
        grc_id=context["grcs"]["Сборочный участок"]["id"], profession_id=context["professions"]["Сборщик"]["id"],
        qualification_id=context["qualification"]["id"],
        setup_time=Decimal("15"), piece_time=Decimal("30"),
    ))
    pc_cable = run(client, create_route_operation(
        computer_product["id"], position=30, kind="purchase", resource_product_id=context["cable"]["id"],
    ))
    run(client, create_operation_input(pc_assembly["id"], pc_pick["id"], quantity=Decimal("1"), unit_id=context["pieces"]["id"]))
    run(client, create_operation_input(pc_pick["id"], pc_cable["id"], quantity=Decimal("2"), unit_id=context["pieces"]["id"]))
    run(client, create_operation_resource(
        pc_assembly["id"], product_id=context["screwdriver"]["id"], quantity=Decimal("1"), note="Крестовая",
    ))

    other_product = api.create_product(category["id"], "Прочее изделие", price="5")
    node_version = make_version(app_client, admin_headers, node_product["id"])
    other_version = make_version(app_client, admin_headers, other_product["id"])
    pc_version = make_version(app_client, admin_headers, computer_product["id"], [
        make_item(node_version, context["pieces"], "2", position=10),
        make_item(other_version, context["pieces"], "1", position=20),
    ])
    context.update({
        "computer": computer_product, "computer_version": pc_version, "node": node_product,
        "other": other_product,
    })
    return context


def test_find_tm_lists_routes_of_all_nodes_with_depth(routed_tree):
    result = run(routed_tree["client"], find_technology_route(
        routed_tree["computer"]["id"], production_quantity=Decimal("2"),
    ))
    assert result["product_id"] == routed_tree["computer"]["id"]
    assert result["version_id"] == routed_tree["computer_version"]["id"]
    assert len(result["nodes"]) == 3

    root, node, other = result["nodes"]
    assert root["level"] == 0 and root["path"] == [] and Decimal(root["quantity"]) == 2
    assert root["product"]["name"] == "Игровой ПК"
    assert root["has_route"] is True and root["typical_process_id"] is None
    assert node["level"] == 1 and len(node["path"]) == 1 and Decimal(node["quantity"]) == 4
    assert node["product"]["name"] == "Кабельный узел" and node["has_route"] is True
    assert other["level"] == 1 and other["product"]["name"] == "Прочее изделие"
    assert other["has_route"] is False and other["note"] == "Маршрут не задан" and other["operations"] == []

    operations = root["operations"]
    assert [operation["position"] for operation in operations] == [10, 20, 30]
    assembly = operations[1]
    assert assembly["operation_class_name"] == "Сборка"
    assert assembly["grc_name"] == "Сборочный участок"
    assert assembly["profession_name"] == "Сборщик"
    assert assembly["qualification"] == "Специалист"
    assert assembly["setup_time"] == Decimal("15") and assembly["piece_time"] == Decimal("30")
    assert assembly["inputs"][0]["in_name"] == "Комплектация ПК"
    assert assembly["resources"][0]["product_name"] == "Отвёртка"
    assert assembly["resources"][0]["note"] == "Крестовая"
    purchase = operations[2]
    assert purchase["kind"] == "purchase" and purchase["resource_product_name"] == "Кабель"
    pick = operations[0]
    assert pick["inputs"][0]["in_resource_product_name"] == "Кабель"
    assert Decimal(pick["inputs"][0]["quantity"]) == 2

    node_operations = node["operations"]
    assert [operation["position"] for operation in node_operations] == [10, 20]
    assert node_operations[0]["inputs"][0]["in_resource_product_name"] == "Разъём"


def test_find_tm_root_without_route_is_marked(routed_tree):
    result = run(routed_tree["client"], find_technology_route(
        routed_tree["other"]["id"], production_quantity=Decimal("1"),
    ))
    assert len(result["nodes"]) == 1
    node = result["nodes"][0]
    assert node["has_route"] is False and node["note"] == "Маршрут не задан"


def test_find_tm_version_and_validation_errors(routed_tree):
    client = routed_tree["client"]
    result = run(client, find_technology_route(
        routed_tree["computer"]["id"], production_quantity=Decimal("1"),
        version_id=routed_tree["computer_version"]["id"],
    ))
    assert result["version_id"] == routed_tree["computer_version"]["id"]
    with pytest.raises(TreeError, match="не найдена"):
        run(client, find_technology_route(
            routed_tree["computer"]["id"], production_quantity=Decimal("1"),
            version_id=routed_tree["computer_version"]["id"] + 9999,
        ))
    with pytest.raises(TreeError, match="не найдено"):
        run(client, find_technology_route(999999, production_quantity=Decimal("1")))
    with pytest.raises(TreeError, match="положительным"):
        run(client, find_technology_route(
            routed_tree["computer"]["id"], production_quantity=Decimal("0"),
        ))
