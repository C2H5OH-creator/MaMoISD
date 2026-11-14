"""Справочники маршрутной технологии (0013): CRUD слоя БД и ограничения при прямой записи."""
from decimal import Decimal

import asyncpg
import pytest
from alembic import command

from src.db import TreeError
from src.db.technology import (
    create_department,
    create_grc,
    create_operation_class,
    create_profession,
    delete_department,
    delete_grc,
    delete_operation_class,
    delete_profession,
    delete_profession_rate,
    get_department,
    get_grc,
    get_operation_class,
    get_profession,
    list_departments,
    list_grcs,
    list_operation_classes,
    list_profession_rates,
    list_professions,
    set_profession_rate,
    update_department,
    update_grc,
    update_operation_class,
    update_profession,
)
from src.tests.db_support import _query


def run(client, coro):
    """Выполнить корутину слоя БД в loop приложения (engine привязан к нему)."""
    return client.portal.call(lambda: coro)


def qualification_enum(api):
    enumeration = api.create_enumeration("Квалификации")
    values = {}
    for priority, name in enumerate(["Стажёр", "Специалист", "Старший"], start=1):
        values[name] = api.create_enumeration_value(enumeration["id"], value=name, priority=priority)
    return values


def test_department_crud_and_code_uniqueness(app_client):
    created = run(app_client, create_department(code="PROD", name="Производство", description="Цех и склад"))
    assert created["code"] == "PROD" and created["name"] == "Производство"
    assert run(app_client, get_department(created["id"])) == created
    assert run(app_client, list_departments()) == [created]

    updated = run(app_client, update_department(created["id"], code="prod-2", name="Производство и склад", description=None))
    assert updated["code"] == "prod-2" and updated["description"] is None

    with pytest.raises(TreeError, match="обозначение"):
        run(app_client, create_department(code="PROD-2", name="Дубль"))
    with pytest.raises(TreeError, match="не найдено"):
        run(app_client, get_department(999999))

    run(app_client, delete_department(created["id"]))
    assert run(app_client, list_departments()) == []
    with pytest.raises(TreeError, match="не найдено"):
        run(app_client, delete_department(created["id"]))


def test_grc_lifecycle_and_department_guard(app_client):
    department = run(app_client, create_department(code="PROD", name="Производство"))
    grc = run(app_client, create_grc(code="ASSY", name="Сборочный участок", department_id=department["id"]))
    assert run(app_client, get_grc(grc["id"]))["department_id"] == department["id"]
    assert [row["code"] for row in run(app_client, list_grcs())] == ["ASSY"]

    with pytest.raises(TreeError, match=r"Подразделение с id=\d+ не найдено"):
        run(app_client, create_grc(code="BAD", name="Без подразделения", department_id=999999))
    with pytest.raises(TreeError, match="не найдено"):
        run(app_client, update_grc(grc["id"], code="ASSY-2", name="Сборочный участок", department_id=999999))

    moved = run(app_client, update_grc(grc["id"], code="ASSY-2", name="Сборочный участок", department_id=None))
    assert moved["department_id"] is None and moved["code"] == "ASSY-2"

    bound = run(app_client, create_grc(code="WH", name="Склад", department_id=department["id"]))
    with pytest.raises(TreeError, match="привязаны ГРЦ"):
        run(app_client, delete_department(department["id"]))
    run(app_client, delete_grc(bound["id"]))
    run(app_client, delete_department(department["id"]))


def test_profession_and_rates(api):
    client = api.client
    qualifications = qualification_enum(api)
    profession = run(client, create_profession(code="ASSEMBLER", name="Сборщик"))
    other = run(client, create_profession(code="PACKER", name="Упаковщик"))

    rate = run(client, set_profession_rate(profession["id"], qualifications["Специалист"]["id"], Decimal("450.00")))
    assert rate["hourly_rate"] == Decimal("450.00")
    replaced = run(client, set_profession_rate(profession["id"], qualifications["Специалист"]["id"], Decimal("500.00")))
    assert replaced["hourly_rate"] == Decimal("500.00")
    run(client, set_profession_rate(profession["id"], qualifications["Стажёр"]["id"], Decimal("300.00")))
    run(client, set_profession_rate(other["id"], qualifications["Старший"]["id"], Decimal("600.00")))

    rates = run(client, list_profession_rates())
    assert len(rates) == 3
    by_profession = run(client, list_profession_rates(profession["id"]))
    assert {row["qualification"] for row in by_profession} == {"Специалист", "Стажёр"}
    assert all(row["profession_name"] for row in rates)

    with pytest.raises(TreeError, match="отрицательной"):
        run(client, set_profession_rate(profession["id"], qualifications["Старший"]["id"], Decimal("-1")))
    with pytest.raises(TreeError, match="не найдена"):
        run(client, set_profession_rate(999999, qualifications["Старший"]["id"], Decimal("1")))
    child_enum = api.create_enumeration("Дочернее перечисление")
    parent_enum = api.create_enumeration("Родительское перечисление")
    nested_link = api.create_enumeration_value(parent_enum["id"], child_enum_id=child_enum["id"])
    with pytest.raises(TreeError, match="конечное значение"):
        run(client, set_profession_rate(profession["id"], nested_link["id"], Decimal("1")))

    run(client, delete_profession_rate(profession["id"], qualifications["Специалист"]["id"]))
    assert {row["qualification"] for row in run(client, list_profession_rates(profession["id"]))} == {"Стажёр"}
    with pytest.raises(TreeError, match="не найдена"):
        run(client, delete_profession_rate(profession["id"], qualifications["Специалист"]["id"]))

    run(client, delete_profession(other["id"]))
    assert [row["code"] for row in run(client, list_professions())] == ["ASSEMBLER"]


def test_operation_class_hierarchy_and_cycle_rejection(app_client):
    assembly = run(app_client, create_operation_class(code="ASM", name="Сборочные операции"))
    mounting = run(app_client, create_operation_class(code="MOUNT", name="Сборка", parent_id=assembly["id"]))
    cable = run(app_client, create_operation_class(code="CABLE", name="Кабель-менеджмент", parent_id=mounting["id"]))
    packaging = run(app_client, create_operation_class(code="PACK-OP", name="Упаковка"))

    assert run(app_client, get_operation_class(cable["id"]))["parent_id"] == mounting["id"]
    assert len(run(app_client, list_operation_classes())) == 4

    with pytest.raises(TreeError, match="цикл"):
        run(app_client, update_operation_class(assembly["id"], code="ASM", name="Сборочные операции", parent_id=cable["id"]))
    with pytest.raises(TreeError, match="цикл"):
        run(app_client, update_operation_class(assembly["id"], code="ASM", name="Сборочные операции", parent_id=assembly["id"]))
    with pytest.raises(TreeError, match="не найден"):
        run(app_client, create_operation_class(code="GHOST", name="Призрак", parent_id=999999))

    moved = run(app_client, update_operation_class(packaging["id"], code="PACK-OP", name="Упаковка", parent_id=assembly["id"]))
    assert moved["parent_id"] == assembly["id"]

    with pytest.raises(TreeError, match="подклассы"):
        run(app_client, delete_operation_class(assembly["id"]))
    run(app_client, delete_operation_class(cable["id"]))
    run(app_client, delete_operation_class(mounting["id"]))
    run(app_client, delete_operation_class(packaging["id"]))
    run(app_client, delete_operation_class(assembly["id"]))
    assert run(app_client, list_operation_classes()) == []


def test_operation_class_cycle_rejected_by_database_trigger(migration_database):
    database, config = migration_database
    command.upgrade(config, "head")
    _query(database, "INSERT INTO operation_classes(code,name) VALUES ('A','Класс A'),('B','Класс B')")
    _query(database, "UPDATE operation_classes SET parent_id=1 WHERE id=2")
    with pytest.raises(asyncpg.CheckViolationError):
        _query(database, "UPDATE operation_classes SET parent_id=2 WHERE id=1")
    rows = _query(database, "SELECT id,parent_id FROM operation_classes ORDER BY id")
    assert [(row["id"], row["parent_id"]) for row in rows] == [(1, None), (2, 1)]
    command.check(config)


def test_dictionary_code_unique_case_insensitive_in_database(migration_database):
    database, config = migration_database
    command.upgrade(config, "head")
    _query(database, "INSERT INTO professions(code,name) VALUES ('ASSEMBLER','Сборщик')")
    with pytest.raises(asyncpg.UniqueViolationError):
        _query(database, "INSERT INTO professions(code,name) VALUES ('assembler','Дубль')")
    command.check(config)
