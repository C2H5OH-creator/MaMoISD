"""Маршрут изделия (0014): CRUD операций, входные ресурсы, оснастка, ограничения."""
from decimal import Decimal

import asyncpg
import pytest
from alembic import command

from src.db import TreeError
from src.db.technology import (
    create_department,
    create_grc,
    create_operation_class,
    create_operation_input,
    create_operation_resource,
    create_profession,
    create_route_operation,
    delete_operation_input,
    delete_operation_resource,
    delete_route_operation,
    get_route_operation,
    list_operation_inputs,
    list_operation_resources,
    list_route_operations,
    update_route_operation,
)
from src.tests.db_support import _query, _snapshot


def run(client, coro):
    return client.portal.call(lambda: coro)


@pytest.fixture
def technology(api):
    client = api.client
    department = run(client, create_department(code="PROD", name="Производство"))
    dictionaries = {
        "grcs": {
            "Склад": run(client, create_grc(code="WH", name="Склад", department_id=department["id"])),
            "Сборочный участок": run(client, create_grc(code="ASSY", name="Сборочный участок", department_id=department["id"])),
        },
        "professions": {
            "Сборщик": run(client, create_profession(code="ASSEMBLER", name="Сборщик")),
            "Комплектовщик": run(client, create_profession(code="PICKER", name="Комплектовщик")),
        },
        "classes": {
            "Комплектация": run(client, create_operation_class(code="PICK", name="Комплектация")),
            "Сборка": run(client, create_operation_class(code="ASM", name="Сборка")),
        },
    }
    qualifications = {}
    enumeration = api.create_enumeration("Квалификации")
    for priority, name in enumerate(["Стажёр", "Специалист", "Старший"], start=1):
        qualifications[name] = api.create_enumeration_value(enumeration["id"], value=name, priority=priority)
    category = api.create_category("Сборка ПК", code="ASM-PC")
    product = api.create_product(category["id"], "Тестовый ПК", price="1000.00")
    component_category = api.create_category("Комплектующие", code="PARTS")
    component = api.create_product(component_category["id"], "Комплектующее", price="100.00")
    unit = api.create_unit("Штуки", "шт")
    return {
        "client": client, "dictionaries": dictionaries, "qualifications": qualifications,
        "product": product, "component": component, "unit": unit,
    }


def production_payload(technology, cls="Сборка", grc="Сборочный участок", prof="Сборщик", qual="Специалист"):
    return {
        "kind": "production",
        "operation_class_id": technology["dictionaries"]["classes"][cls]["id"],
        "grc_id": technology["dictionaries"]["grcs"][grc]["id"],
        "profession_id": technology["dictionaries"]["professions"][prof]["id"],
        "qualification_id": technology["qualifications"][qual]["id"],
        "setup_time": Decimal("15"),
        "piece_time": Decimal("45"),
    }


def test_route_operations_crud(technology):
    client = technology["client"]
    product_id = technology["product"]["id"]
    first = run(client, create_route_operation(
        product_id, position=10, name="Сборка системного блока", **production_payload(technology),
    ))
    second = run(client, create_route_operation(
        product_id, position=20, kind="purchase",
        resource_product_id=technology["component"]["id"], lead_time=Decimal("3"),
    ))
    assert first["kind"] == "production"
    assert first["operation_class_name"] == "Сборка" and first["grc_name"] == "Сборочный участок"
    assert first["profession_name"] == "Сборщик" and first["qualification"] == "Специалист"
    assert second["kind"] == "purchase" and second["resource_product_name"] == "Комплектующее"
    assert second["lead_time"] == Decimal("3")

    rows = run(client, list_route_operations(product_id))
    assert [row["id"] for row in rows] == [first["id"], second["id"]]

    updated = run(client, update_route_operation(
        second["id"], kind="purchase", position=5,
        resource_product_id=technology["component"]["id"], lead_time=Decimal("2"),
    ))
    assert updated["position"] == 5
    assert [row["position"] for row in run(client, list_route_operations(product_id))] == [5, 10]

    with pytest.raises(TreeError, match="уже занята"):
        run(client, create_route_operation(product_id, position=10, **production_payload(technology, cls="Комплектация", grc="Склад", prof="Комплектовщик")))
    with pytest.raises(TreeError, match="не найден"):
        run(client, get_route_operation(999999))

    run(client, delete_route_operation(first["id"]))
    run(client, delete_route_operation(second["id"]))
    assert run(client, list_route_operations(product_id)) == []


def test_kind_field_rules(technology):
    client = technology["client"]
    product_id = technology["product"]["id"]
    payload = production_payload(technology)

    with pytest.raises(TreeError, match="обязательны"):
        run(client, create_route_operation(product_id, position=10, kind="production",
                                           operation_class_id=payload["operation_class_id"]))
    with pytest.raises(TreeError, match="ресурсное изделие"):
        run(client, create_route_operation(product_id, position=10, kind="purchase"))
    with pytest.raises(TreeError, match="не может иметь"):
        run(client, create_route_operation(product_id, position=10, kind="purchase",
                                           resource_product_id=technology["component"]["id"],
                                           setup_time=Decimal("5")))
    with pytest.raises(TreeError, match="Топер"):
        run(client, create_route_operation(product_id, position=10, lead_time=Decimal("1"), **payload))
    with pytest.raises(TreeError, match="не может быть отрицательным"):
        run(client, create_route_operation(product_id, position=10, kind="production",
                                           setup_time=Decimal("-1"), piece_time=Decimal("10"),
                                           operation_class_id=payload["operation_class_id"],
                                           grc_id=payload["grc_id"], profession_id=payload["profession_id"],
                                           qualification_id=payload["qualification_id"]))
    with pytest.raises(TreeError, match="своего же маршрута"):
        run(client, create_route_operation(product_id, position=10, kind="purchase", resource_product_id=product_id))
    with pytest.raises(TreeError, match="не найден"):
        run(client, create_route_operation(product_id, position=10, kind="purchase", resource_product_id=999999))
    with pytest.raises(TreeError, match="не найден"):
        run(client, create_route_operation(product_id, position=10, grc_id=999999, **{
            key: value for key, value in payload.items() if key != "grc_id"
        }))


def test_operation_inputs_lifecycle(technology):
    client = technology["client"]
    product_id = technology["product"]["id"]
    assembling = run(client, create_route_operation(product_id, position=10, **production_payload(technology)))
    cable = run(client, create_route_operation(product_id, position=20, **production_payload(technology, cls="Комплектация", grc="Склад", prof="Комплектовщик")))
    purchase = run(client, create_route_operation(
        product_id, position=30, kind="purchase", resource_product_id=technology["component"]["id"],
    ))

    first = run(client, create_operation_input(
        cable["id"], purchase["id"], quantity=Decimal("2"), unit_id=technology["unit"]["id"],
    ))
    assert first["in_kind"] == "purchase" and first["in_resource_product_name"] == "Комплектующее"
    assert first["unit_short_name"] == "шт"

    second = run(client, create_operation_input(
        assembling["id"], cable["id"], quantity=Decimal("1"), for_quantity=Decimal("1"),
        unit_id=technology["unit"]["id"],
    ))
    assert second["in_kind"] == "production" and second["in_position"] == 20
    assert [row["id"] for row in run(client, list_operation_inputs(assembling["id"]))] == [second["id"]]

    with pytest.raises(TreeError, match="уже задан"):
        run(client, create_operation_input(assembling["id"], cable["id"], quantity=Decimal("1"), unit_id=technology["unit"]["id"]))
    with pytest.raises(TreeError, match="самой себя"):
        run(client, create_operation_input(cable["id"], cable["id"], quantity=Decimal("1"), unit_id=technology["unit"]["id"]))
    with pytest.raises(TreeError, match="положительной"):
        run(client, create_operation_input(assembling["id"], purchase["id"], quantity=Decimal("0"), unit_id=technology["unit"]["id"]))
    with pytest.raises(TreeError, match="не найден"):
        run(client, create_operation_input(assembling["id"], 999999, quantity=Decimal("1"), unit_id=technology["unit"]["id"]))

    run(client, delete_operation_input(second["id"]))
    with pytest.raises(TreeError, match="не найден"):
        run(client, delete_operation_input(second["id"]))

    # Закупную позицию нельзя удалить, пока она поставляет ресурс.
    with pytest.raises(TreeError, match="ссылается входной ресурс"):
        run(client, delete_route_operation(purchase["id"]))
    run(client, delete_route_operation(cable["id"]))
    run(client, delete_route_operation(purchase["id"]))
    run(client, delete_route_operation(assembling["id"]))


def test_input_cycle_and_cross_product_rejected(technology, api):
    client = technology["client"]
    product_id = technology["product"]["id"]
    first = run(client, create_route_operation(product_id, position=10, **production_payload(technology)))
    second = run(client, create_route_operation(product_id, position=20, **production_payload(technology, cls="Комплектация", grc="Склад", prof="Комплектовщик")))
    third = run(client, create_route_operation(product_id, position=30, **production_payload(technology, cls="Сборка", prof="Сборщик", qual="Стажёр")))

    run(client, create_operation_input(second["id"], first["id"], quantity=Decimal("1"), unit_id=technology["unit"]["id"]))
    with pytest.raises(TreeError, match="цикл"):
        run(client, create_operation_input(first["id"], second["id"], quantity=Decimal("1"), unit_id=technology["unit"]["id"]))
    # Транзитивный цикл: first -> third -> second -> first.
    run(client, create_operation_input(first["id"], third["id"], quantity=Decimal("1"), unit_id=technology["unit"]["id"]))
    with pytest.raises(TreeError, match="цикл"):
        run(client, create_operation_input(third["id"], second["id"], quantity=Decimal("1"), unit_id=technology["unit"]["id"]))

    other_category = api.create_category("Другие изделия", code="OTHER")
    other_product = api.create_product(other_category["id"], "Другой ПК", price="1.00")
    foreign = run(client, create_route_operation(other_product["id"], position=10, **production_payload(technology)))
    with pytest.raises(TreeError, match="того же изделия"):
        run(client, create_operation_input(first["id"], foreign["id"], quantity=Decimal("1"), unit_id=technology["unit"]["id"]))

    # Позиция закупки не может ничего потреблять.
    purchase = run(client, create_route_operation(product_id, position=40, kind="purchase", resource_product_id=technology["component"]["id"]))
    with pytest.raises(TreeError, match="производственной"):
        run(client, create_operation_input(purchase["id"], first["id"], quantity=Decimal("1"), unit_id=technology["unit"]["id"]))


def test_operation_resources_lifecycle(technology, api):
    client = technology["client"]
    product_id = technology["product"]["id"]
    operation = run(client, create_route_operation(product_id, position=10, **production_payload(technology)))
    tools_category = api.create_category("Инструменты", code="TOOLS")
    screwdriver = api.create_product(tools_category["id"], "Отвёртка", price="500.00")

    resource = run(client, create_operation_resource(operation["id"], product_id=screwdriver["id"], quantity=Decimal("1"), note="Крестовая"))
    assert resource["product_name"] == "Отвёртка"
    assert run(client, list_operation_resources(operation["id"]))[0]["note"] == "Крестовая"

    with pytest.raises(TreeError, match="не найден"):
        run(client, create_operation_resource(operation["id"], product_id=999999))
    with pytest.raises(TreeError, match="положительным"):
        run(client, create_operation_resource(operation["id"], product_id=screwdriver["id"], quantity=Decimal("0")))

    run(client, delete_operation_resource(resource["id"]))
    assert run(client, list_operation_resources(operation["id"])) == []
    with pytest.raises(TreeError, match="не найден"):
        run(client, delete_operation_resource(resource["id"]))


def test_route_cycle_rejected_by_database_trigger(migration_database):
    database, config = migration_database
    command.upgrade(config, "head")
    _query(database, "INSERT INTO products(name,category_id,price) VALUES ('Изделие',1,10),('Ресурс',1,5),('Чужое изделие',1,7)")
    _query(database, "INSERT INTO operation_classes(code,name) VALUES ('ASM','Сборка')")
    _query(database, "INSERT INTO professions(code,name) VALUES ('W','Рабочий')")
    _query(database, "INSERT INTO grcs(code,name) VALUES ('G','Участок')")
    _query(database, "INSERT INTO enumerations(name) VALUES ('Квалификации')")
    _query(database, "INSERT INTO enumeration_values(enum_id,item_type,value) VALUES (1,'value','Разряд')")
    _query(database, "INSERT INTO measurement_units(full_name,short_name) VALUES ('Штуки','шт')")
    _query(database,
           "INSERT INTO route_operations(product_id,kind,position,operation_class_id,grc_id,profession_id,qualification_id,setup_time,piece_time)"
           " VALUES (1,'production',10,1,1,1,1,5,5),(1,'production',20,1,1,1,1,5,5)")
    _query(database, "INSERT INTO route_operations(product_id,kind,position,resource_product_id) VALUES (2,'purchase',30,1)")
    _query(database, "INSERT INTO operation_inputs(out_operation_id,in_operation_id,quantity,unit_id) VALUES (2,1,1,1)")
    before = _snapshot(database)
    with pytest.raises(asyncpg.CheckViolationError):
        _query(database, "INSERT INTO operation_inputs(out_operation_id,in_operation_id,quantity,unit_id) VALUES (1,2,1,1)")
    assert _snapshot(database) == before
    # Перекрёстное изделие тоже отклоняется триггером.
    with pytest.raises(asyncpg.CheckViolationError):
        _query(database, "INSERT INTO operation_inputs(out_operation_id,in_operation_id,quantity,unit_id) VALUES (2,3,1,1)")
    command.check(config)


def test_route_operation_kind_checks_in_database(migration_database):
    database, config = migration_database
    command.upgrade(config, "head")
    _query(database, "INSERT INTO products(name,category_id,price) VALUES ('Изделие',1,10),('Ресурс',1,5)")
    with pytest.raises(asyncpg.CheckViolationError):
        _query(database, "INSERT INTO route_operations(product_id,kind,position) VALUES (1,'purchase',10)")
    with pytest.raises(asyncpg.CheckViolationError):
        _query(database, "INSERT INTO route_operations(product_id,kind,position,resource_product_id,setup_time) VALUES (1,'purchase',10,2,5)")
    with pytest.raises(asyncpg.CheckViolationError):
        _query(database, "INSERT INTO route_operations(product_id,kind,position,resource_product_id) VALUES (1,'purchase',10,1)")
    _query(database, "INSERT INTO route_operations(product_id,kind,position,resource_product_id,lead_time) VALUES (1,'purchase',10,2,2)")
    with pytest.raises(asyncpg.CheckViolationError):
        _query(database, "INSERT INTO route_operations(product_id,kind,position) VALUES (1,'purchase',10)")
    command.check(config)
