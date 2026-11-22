"""Типовые техпроцессы (0015): шаблоны, операции с формулами, назначение изделиям."""
from decimal import Decimal

import asyncpg
import pytest
from alembic import command

from src.db import TreeError
from src.db.technology import (
    assign_typical_process,
    create_grc,
    create_operation_class,
    create_profession,
    create_route_operation,
    create_typical_process,
    create_typical_process_operation,
    create_typical_process_resource,
    delete_typical_process,
    delete_typical_process_operation,
    delete_typical_process_resource,
    get_typical_process,
    list_typical_process_operations,
    list_typical_process_resources,
    list_typical_processes,
    remove_typical_process,
    update_typical_process,
    update_typical_process_operation,
    update_typical_process_resource,
)
from src.tests.db_support import _query, _snapshot


def run(client, coro):
    return client.portal.call(lambda: coro)


@pytest.fixture
def typical_context(api):
    client = api.client
    context = {
        "client": client,
        "grc": run(client, create_grc(code="BENCH", name="Тестовый стенд")),
        "profession": run(client, create_profession(code="TESTER", name="Тестировщик")),
        "class": run(client, create_operation_class(code="TEST-OP", name="Тестирование")),
    }
    enumeration = api.create_enumeration("Квалификации")
    context["qualification"] = api.create_enumeration_value(enumeration["id"], value="Специалист", priority=10)
    category = api.create_category("Изделия с ТПП", code="TPP")
    context.update({
        "api": api,
        "product": api.create_product(category["id"], "Изделие с типовым ТП", price="1000.00"),
    })
    resource_category = api.create_category("Расходники", code="CONSUMABLES")
    context["resource"] = api.create_product(resource_category["id"], "Расходный материал", price="10.00")
    context["unit"] = api.create_unit("Граммы", "г")
    context["parameter"] = api.create_parameter("test_duration_min", name="Длительность теста, мин", parameter_type="integer")
    context["category"] = category
    return context


def create_template(context, code="TP-TEST"):
    return run(context["client"], create_typical_process(code=code, name="Типовое тестирование"))


def add_operation(context, process_id, position=10, parameter_id=None, coef=Decimal("2")):
    return run(context["client"], create_typical_process_operation(
        process_id, position=position,
        operation_class_id=context["class"]["id"], grc_id=context["grc"]["id"],
        profession_id=context["profession"]["id"], qualification_id=context["qualification"]["id"],
        setup_time=Decimal("10"), piece_time_base=Decimal("30"),
        piece_time_coef=coef, piece_time_parameter_id=parameter_id,
    ))


def test_typical_process_crud_and_assign_lifecycle(typical_context):
    client = typical_context["client"]
    process = create_template(typical_context)
    assert run(client, get_typical_process(process["id"]))["code"] == "TP-TEST"
    assert len(run(client, list_typical_processes())) == 1

    updated = run(client, update_typical_process(process["id"], code="TP-TEST-2", name="Типовое тестирование"))
    assert updated["code"] == "TP-TEST-2"
    with pytest.raises(TreeError, match="обозначение"):
        run(client, create_typical_process(code="tp-test-2", name="Дубль"))

    product = typical_context["product"]
    assigned = run(client, assign_typical_process(product["id"], process["id"]))
    assert assigned["typical_process_id"] == process["id"]

    # Используемый ТПП неизменяем.
    with pytest.raises(TreeError, match="неизменяем"):
        run(client, update_typical_process(process["id"], code="X", name="Y"))
    with pytest.raises(TreeError, match="неизменяем"):
        run(client, delete_typical_process(process["id"]))

    cleared = run(client, remove_typical_process(product["id"]))
    assert cleared["typical_process_id"] is None
    renamed = run(client, update_typical_process(process["id"], code="TP-FINAL", name="Типовое тестирование"))
    assert renamed["code"] == "TP-FINAL"
    run(client, delete_typical_process(process["id"]))
    assert run(client, list_typical_processes()) == []


def test_typical_process_operations_and_validation(typical_context):
    client = typical_context["client"]
    process = create_template(typical_context)
    operation = add_operation(typical_context, process["id"], parameter_id=typical_context["parameter"]["id"])

    assert operation["operation_class_name"] == "Тестирование"
    assert operation["grc_name"] == "Тестовый стенд"
    assert operation["profession_name"] == "Тестировщик"
    assert operation["qualification"] == "Специалист"
    assert operation["piece_time_parameter_code"] == "test_duration_min"
    assert [row["id"] for row in run(client, list_typical_process_operations(process["id"]))] == [operation["id"]]

    with pytest.raises(TreeError, match="уже занята"):
        add_operation(typical_context, process["id"], position=10)
    with pytest.raises(TreeError, match="отрицательным"):
        run(client, create_typical_process_operation(
            process["id"], position=20, operation_class_id=typical_context["class"]["id"],
            grc_id=typical_context["grc"]["id"], profession_id=typical_context["profession"]["id"],
            qualification_id=typical_context["qualification"]["id"],
            setup_time=Decimal("10"), piece_time_base=Decimal("30"), piece_time_coef=Decimal("-1"),
        ))
    # Квалификация-ссылка на вложенное перечисление отклоняется.
    child_enum = typical_context["api"].create_enumeration("Дочернее перечисление")
    parent_enum = typical_context["api"].create_enumeration("Ещё одно родительское")
    nested_link = typical_context["api"].create_enumeration_value(parent_enum["id"], child_enum_id=child_enum["id"])
    with pytest.raises(TreeError, match="конечным значением"):
        run(client, create_typical_process_operation(
            process["id"], position=25, operation_class_id=typical_context["class"]["id"],
            grc_id=typical_context["grc"]["id"], profession_id=typical_context["profession"]["id"],
            qualification_id=nested_link["id"], setup_time=Decimal("1"), piece_time_base=Decimal("1"),
        ))

    updated = run(client, update_typical_process_operation(
        operation["id"], position=15,
        operation_class_id=typical_context["class"]["id"], grc_id=typical_context["grc"]["id"],
        profession_id=typical_context["profession"]["id"], qualification_id=typical_context["qualification"]["id"],
        setup_time=Decimal("12"), piece_time_base=Decimal("35"),
        piece_time_coef=Decimal("3"), piece_time_parameter_id=typical_context["parameter"]["id"],
    ))
    assert updated["position"] == 15 and updated["piece_time_coef"] == Decimal("3")

    resource = run(client, create_typical_process_resource(
        operation["id"], product_id=typical_context["resource"]["id"], unit_id=typical_context["unit"]["id"],
        quantity_base=Decimal("5"), quantity_coef=Decimal("1"),
        parameter_id=typical_context["parameter"]["id"],
    ))
    assert resource["product_name"] == "Расходный материал" and resource["unit_short_name"] == "г"
    assert run(client, list_typical_process_resources(operation["id"]))[0]["parameter_code"] == "test_duration_min"

    with pytest.raises(TreeError, match="положительной"):
        run(client, create_typical_process_resource(
            operation["id"], product_id=typical_context["resource"]["id"], unit_id=typical_context["unit"]["id"],
            quantity_base=Decimal("0"),
        ))
    with pytest.raises(TreeError, match="не найден"):
        run(client, create_typical_process_resource(
            operation["id"], product_id=999999, unit_id=typical_context["unit"]["id"],
            quantity_base=Decimal("1"),
        ))
    resource_updated = run(client, update_typical_process_resource(
        resource["id"], product_id=typical_context["resource"]["id"], unit_id=typical_context["unit"]["id"],
        quantity_base=Decimal("6"), quantity_coef=Decimal("0"),
    ))
    assert resource_updated["quantity_base"] == Decimal("6") and resource_updated["parameter_id"] is None
    run(client, delete_typical_process_resource(resource["id"]))
    assert run(client, list_typical_process_resources(operation["id"])) == []
    run(client, delete_typical_process_operation(operation["id"]))
    assert run(client, list_typical_process_operations(process["id"])) == []


def test_assign_requires_parameters_and_own_route_guard(typical_context):
    client = typical_context["client"]
    process = create_template(typical_context)
    parameter = typical_context["parameter"]
    operation = add_operation(typical_context, process["id"], parameter_id=parameter["id"])
    product = typical_context["product"]

    # Параметр формулы не назначен категории изделия.
    with pytest.raises(TreeError, match="не назначен категории"):
        run(client, assign_typical_process(product["id"], process["id"]))

    typical_context["api"].assign_parameter(typical_context["category"]["id"], parameter["id"], is_required=True)
    typical_context["api"].set_parameter_value(product["id"], parameter["id"], {"val_int": 60})
    assigned = run(client, assign_typical_process(product["id"], process["id"]))
    assert assigned["typical_process_id"] == process["id"]

    # Изделию с ТПП нельзя добавить собственный маршрут.
    with pytest.raises(TreeError, match="не может быть собственного маршрута"):
        run(client, create_route_operation(product["id"], position=10, kind="purchase",
                                           resource_product_id=typical_context["resource"]["id"]))

    other_product = typical_context["api"].create_product(typical_context["category"]["id"], "Свой маршрут", price="2.00")
    run(client, create_route_operation(other_product["id"], position=10, kind="purchase",
                                       resource_product_id=typical_context["resource"]["id"]))
    with pytest.raises(TreeError, match="уже есть собственный маршрут"):
        run(client, assign_typical_process(other_product["id"], process["id"]))
    with pytest.raises(TreeError, match="не найден"):
        run(client, assign_typical_process(product["id"], 999999))
    with pytest.raises(TreeError, match="не найден"):
        run(client, get_typical_process(999999))

    # После назначения шаблон тоже замораживается.
    with pytest.raises(TreeError, match="неизменяем"):
        run(client, delete_typical_process_operation(operation["id"]))


def test_typical_process_guards_in_database(migration_database):
    database, config = migration_database
    command.upgrade(config, "head")
    seed_typical(database)
    _query(database, "UPDATE products SET typical_process_id=1 WHERE id=1")
    before = _snapshot(database)
    for sql in [
        "UPDATE typical_processes SET name='Другое' WHERE id=1",
        "DELETE FROM typical_processes WHERE id=1",
        "UPDATE typical_process_operations SET setup_time=99 WHERE id=1",
        "INSERT INTO typical_process_operations(typical_process_id,position,operation_class_id,grc_id,profession_id,qualification_id,setup_time,piece_time_base)"
        " VALUES (1,20,1,1,1,1,1,1)",
        "INSERT INTO route_operations(product_id,kind,position,resource_product_id) VALUES (1,'purchase',10,2)",
    ]:
        with pytest.raises(asyncpg.CheckViolationError):
            _query(database, sql)
        assert _snapshot(database) == before
    # У изделия без ТПП собственный маршрут разрешён.
    _query(database, "INSERT INTO route_operations(product_id,kind,position,resource_product_id) VALUES (2,'purchase',10,1)")
    # А назначение ТПП такому изделию — нет.
    with pytest.raises(asyncpg.CheckViolationError):
        _query(database, "UPDATE products SET typical_process_id=1 WHERE id=2")
    command.check(config)


def test_typical_process_coefficients_in_database(migration_database):
    database, config = migration_database
    command.upgrade(config, "head")
    seed_typical(database)
    with pytest.raises(asyncpg.CheckViolationError):
        _query(database, "UPDATE typical_process_operations SET piece_time_coef=-1 WHERE id=1")
    with pytest.raises(asyncpg.CheckViolationError):
        _query(database, "INSERT INTO typical_process_resources(tp_operation_id,product_id,unit_id,quantity_base,quantity_coef)"
               " VALUES (1,2,1,5,-1)")
    with pytest.raises(asyncpg.CheckViolationError):
        _query(database, "INSERT INTO typical_process_resources(tp_operation_id,product_id,unit_id,quantity_base)"
               " VALUES (1,2,1,0)")
    command.check(config)


def seed_typical(database):
    _query(database, "INSERT INTO products(name,category_id,price) VALUES ('Изделие',1,10),('Ресурс',1,5)")
    _query(database, "INSERT INTO operation_classes(code,name) VALUES ('ASM','Сборка')")
    _query(database, "INSERT INTO professions(code,name) VALUES ('W','Рабочий')")
    _query(database, "INSERT INTO grcs(code,name) VALUES ('G','Участок')")
    _query(database, "INSERT INTO enumerations(name) VALUES ('Квалификации')")
    _query(database, "INSERT INTO enumeration_values(enum_id,item_type,value) VALUES (1,'value','Разряд')")
    _query(database, "INSERT INTO measurement_units(full_name,short_name) VALUES ('Штуки','шт')")
    _query(database, "INSERT INTO typical_processes(code,name) VALUES ('TP','Типовой ТП')")
    _query(database,
           "INSERT INTO typical_process_operations(typical_process_id,position,operation_class_id,grc_id,profession_id,qualification_id,setup_time,piece_time_base,piece_time_coef)"
           " VALUES (1,10,1,1,1,1,5,20,2)")
