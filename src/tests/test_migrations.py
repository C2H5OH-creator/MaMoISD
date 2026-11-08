"""Миграции проверяются на отдельных временных БД, независимо от HTTP-фикстур."""

import asyncio
import os
import subprocess
import sys
from argparse import Namespace

import pytest
from alembic import command
from asyncpg import CheckViolationError, UniqueViolationError
from alembic.script import ScriptDirectory
from alembic.util import CommandError
from sqlalchemy.ext.asyncio import create_async_engine

from src.db.engine import build_database_url
from src.tests.db_support import _connect, _query, _snapshot


@pytest.fixture(autouse=True)
def clean_database():
    # В этом модуле нельзя очищать общую БД работающего TestClient.
    yield


def _create_existing_database(database, config):
    # Замороженная модель до Alembic, без вызова upgrade и без версии.
    baseline = ScriptDirectory.from_config(config).get_revision("0001").module

    async def create():
        engine = create_async_engine(build_database_url(database))
        try:
            async with engine.begin() as connection:
                await connection.run_sync(baseline.baseline_metadata().create_all)
        finally:
            await engine.dispose()
    asyncio.run(create())
    statements = [
        "INSERT INTO categories(name) VALUES ('Комплектующие ПК и серверов')",
        "INSERT INTO categories(name,parent_id) VALUES ('Процессоры',1)",
        "INSERT INTO measurement_units(full_name,short_name) VALUES ('Штука','шт')",
        "INSERT INTO enumerations(name) VALUES ('Сокеты')",
        "INSERT INTO enumeration_values(enum_id,value) VALUES (1,'AM5')",
        "INSERT INTO products(name,category_id,price,quantity) VALUES ('Процессор',2,12.34,7)",
        "INSERT INTO parameters(code,name,parameter_type,unit_id) VALUES ('cores','Ядра','integer',1)",
        "INSERT INTO category_parameters(category_id,parameter_id) VALUES (2,1)",
        "INSERT INTO product_parameter_values(product_id,parameter_id,val_int) VALUES (1,1,8)",
        "INSERT INTO specifications(name,enum_value_id) VALUES ('Сокет',1)",
        "INSERT INTO product_specifications(product_id,specification_id) VALUES (1,1)",
    ]
    for statement in statements:
        _query(database, statement)


def _api_process(database, assertions):
    environment = {**os.environ, "POSTGRES_DB": database}
    script = "\n".join([
        "from fastapi.testclient import TestClient",
        "from src.main import app",
        assertions,
    ])
    return subprocess.run(
        [sys.executable, "-c", script], env=environment,
        capture_output=True, text=True, timeout=30,
    )


def test_clean_upgrade_repeat_and_downgrade(migration_database):
    database, config = migration_database
    command.upgrade(config, "head")
    assert _query(database, "SELECT version_num FROM alembic_version")[0][0] == ScriptDirectory.from_config(config).get_current_head()
    command.check(config)
    _query(database, "INSERT INTO categories(name,parent_id,code) VALUES ('Сохранить',1,'KEEP')")
    before = _snapshot(database)
    command.upgrade(config, "head")
    assert _snapshot(database) == before
    command.downgrade(config, "base")
    assert _snapshot(database) == {}
    command.upgrade(config, "head")
    assert len(_query(database, "SELECT * FROM categories")) == 1
    command.check(config)


def test_existing_schema_requires_explicit_adoption_and_preserves_data(migration_database):
    database, config = migration_database
    _create_existing_database(database, config)
    before = _snapshot(database)
    with pytest.raises(CommandError, match="adopt_existing"):
        command.upgrade(config, "0001")
    assert _snapshot(database) == before
    assert _query(database, "SELECT to_regclass('public.alembic_version')")[0][0] is None

    config.cmd_opts = Namespace(x=["adopt_existing=true"])
    command.upgrade(config, "0001")
    assert _snapshot(database) == before
    assert _query(database, "SELECT version_num FROM alembic_version")[0][0] == "0001"


def test_category_migration_preserves_assignments_and_product_values(migration_database):
    database, config = migration_database
    _create_existing_database(database, config)
    _query(database, "INSERT INTO categories(name,parent_id) VALUES ('Потомок',2)")
    _query(database, "INSERT INTO categories(name,parent_id) VALUES ('Ядра',1),('Адаптеры',1)")
    _query(database, "UPDATE category_parameters SET is_required=1, min_value=1, max_value=128")
    _query(database, "INSERT INTO category_parameters(category_id,parameter_id,priority,is_required,is_inherited,source_category_id,min_value,max_value) VALUES (3,1,20,1,1,2,8,256)")
    before = _snapshot(database)
    config.cmd_opts = Namespace(x=["adopt_existing=true"])
    command.upgrade(config, "0002")
    after = _snapshot(database)
    for table in before:
        if table not in {"categories", "category_parameters"}:
            assert after[table] == before[table], table
    categories = _query(database, "SELECT id,code,quantity_unit_id FROM categories ORDER BY id")
    assert [row["code"] for row in categories] == ["ROOT", "CAT-2", "CAT-3", "CAT-4", "CAT-5"]
    assert all(row["quantity_unit_id"] is None for row in categories)
    ordered = _query(database, "SELECT name,sort_order FROM categories WHERE parent_id=1 ORDER BY sort_order,name,id")
    assert [row["name"] for row in ordered] == ["Адаптеры", "Процессоры", "Ядра"]
    assert [row["sort_order"] for row in ordered] == [0, 1, 2]
    assignments = _query(database, "SELECT category_id,is_required,min_value,max_value FROM category_parameters ORDER BY category_id")
    assert len(assignments) == 2 and all(row["is_required"] is True for row in assignments)
    assert assignments[1]["min_value"] == 8 and assignments[1]["max_value"] == 256
    command.downgrade(config, "0001")
    restored = _query(database, "SELECT is_required,is_inherited,source_category_id FROM category_parameters")
    assert all(row["is_required"] == 1 and row["is_inherited"] == 0 and row["source_category_id"] is None for row in restored)
    command.upgrade(config, "0002")
    assert _snapshot(database)["product_parameter_values"] == before["product_parameter_values"]


@pytest.mark.parametrize("alteration", [
    "ALTER TABLE products DROP COLUMN description",
    "ALTER TABLE products ALTER COLUMN quantity TYPE bigint",
    "ALTER TABLE products DROP CONSTRAINT products_category_id_fkey",
    "ALTER TABLE products DROP CONSTRAINT ck_products_price_non_negative, ADD CONSTRAINT ck_products_price_non_negative CHECK (price >= -1)",
    "ALTER TABLE specifications ADD COLUMN product_id integer",
    "ALTER TABLE products ALTER COLUMN id DROP DEFAULT",
    "ALTER TABLE product_specifications DROP CONSTRAINT product_specifications_pkey",
    "ALTER TABLE products DROP CONSTRAINT ck_products_price_non_negative, ADD CONSTRAINT ck_products_price_non_negative CHECK (price >= 0) NOT VALID",
])
def test_adoption_rejects_schema_drift_without_repairs(migration_database, alteration):
    database, config = migration_database
    _create_existing_database(database, config)
    _query(database, alteration)
    before = _snapshot(database)
    config.cmd_opts = Namespace(x=["adopt_existing=true"])
    with pytest.raises(CommandError, match="Схема не соответствует"):
        command.upgrade(config, "head")
    assert _snapshot(database) == before
    assert _query(database, "SELECT to_regclass('public.alembic_version')")[0][0] is None


@pytest.mark.parametrize("alteration", [
    "UPDATE categories SET name='Другой корень' WHERE id=1",
    "INSERT INTO categories(name) VALUES ('Второй корень')",
    "WITH added AS (INSERT INTO categories(name,parent_id) VALUES ('Цикл',2) RETURNING id) UPDATE categories SET parent_id=(SELECT id FROM added) WHERE id=2",
])
def test_adoption_rejects_invalid_category_tree(migration_database, alteration):
    database, config = migration_database
    _create_existing_database(database, config)
    _query(database, alteration)
    before = _snapshot(database)
    config.cmd_opts = Namespace(x=["adopt_existing=true"])
    with pytest.raises(CommandError, match="Подключение отменено"):
        command.upgrade(config, "head")
    assert _snapshot(database) == before
    assert _query(database, "SELECT to_regclass('public.alembic_version')")[0][0] is None


def test_api_refuses_empty_database_without_creating_schema(migration_database):
    database, _ = migration_database
    result = _api_process(database, "with TestClient(app): pass")
    assert result.returncode != 0
    assert "Версия БД" in result.stderr
    assert _query(database, "SELECT tablename FROM pg_tables WHERE schemaname='public'") == []


def test_api_start_and_reads_use_only_readonly_transactions(migration_database):
    database, config = migration_database
    command.upgrade(config, "head")
    before = _snapshot(database)
    result = _api_process(database, "\n".join([
        "import src.db.engine as engine",
        "from sqlalchemy.ext.asyncio import create_async_engine",
        "engine._engine = create_async_engine(engine.build_database_url(), connect_args={'server_settings': {'default_transaction_read_only': 'on'}})",
        "with TestClient(app) as client:",
        "    for path in ['/info/ping', '/database/tree', '/database/info']:",
        "        response = client.get(path)",
        "        assert response.status_code == 200, response.text",
    ]))
    assert result.returncode == 0, result.stderr
    assert _snapshot(database) == before


def test_api_refuses_unknown_revision_and_does_not_repair_root(migration_database):
    database, config = migration_database
    command.upgrade(config, "head")
    _query(database, "UPDATE alembic_version SET version_num='unknown_revision'")
    result = _api_process(database, "with TestClient(app): pass")
    assert result.returncode != 0
    assert "Версия БД" in result.stderr
    assert _query(database, "SELECT version_num FROM alembic_version")[0][0] == "unknown_revision"

    head = ScriptDirectory.from_config(config).get_current_head()
    _query(database, f"UPDATE alembic_version SET version_num='{head}'")
    _query(database, "TRUNCATE categories CASCADE")
    result = _api_process(database, "with TestClient(app): pass")
    assert result.returncode != 0
    assert "единственный корень" in result.stderr
    assert _query(database, "SELECT * FROM categories") == []


def test_product_search_indexes_upgrade_and_downgrade_preserve_data(migration_database):
    database, config = migration_database
    command.upgrade(config, "0003")
    _query(database, "INSERT INTO products(name,category_id,price,quantity) VALUES ('Процессор',1,12.34,7)")
    _query(database, "INSERT INTO parameters(code,name,parameter_type) VALUES ('cores','Ядра','integer')")
    _query(database, "INSERT INTO category_parameters(category_id,parameter_id) VALUES (1,1)")
    _query(database, "INSERT INTO product_parameter_values(product_id,parameter_id,val_int) VALUES (1,1,8)")
    before = _snapshot(database)
    index_names = {
        "ix_products_name_lower_id",
        "ix_products_category_price_id",
        "ix_product_search_int",
        "ix_product_search_real",
        "ix_product_search_datetime",
        "ix_product_search_enum",
    }

    command.upgrade(config, "0004")
    rows = _query(database, "SELECT indexname FROM pg_indexes WHERE schemaname='public'")
    assert index_names <= {row["indexname"] for row in rows}
    assert _query(database, "SELECT version_num FROM alembic_version")[0][0] == "0004"
    assert _snapshot(database) == before

    command.downgrade(config, "0003")
    rows = _query(database, "SELECT indexname FROM pg_indexes WHERE schemaname='public'")
    assert index_names.isdisjoint({row["indexname"] for row in rows})
    assert _snapshot(database) == before


def test_specification_transfer_preserves_values_and_supports_downgrade(migration_database):
    database, config = migration_database
    command.upgrade(config, "0004")
    statements = [
        "INSERT INTO categories(name,parent_id,code) VALUES ('Процессоры',1,'CPU')",
        "INSERT INTO products(name,category_id,price) VALUES ('Первый',2,10),('Второй',2,20)",
        "INSERT INTO measurement_units(full_name,short_name) VALUES ('Гигагерц','ГГц')",
        "INSERT INTO enumerations(name) VALUES ('Сокеты'),('Десктопные сокеты')",
        "INSERT INTO enumeration_values(enum_id,item_type,child_enum_id) VALUES (1,'enum',2)",
        "INSERT INTO enumeration_values(enum_id,value) VALUES (2,'AM5')",
        "INSERT INTO parameters(code,name,parameter_type,unit_id,enum_id) VALUES "
        "('cores','Ядра','integer',NULL,NULL),"
        "('released','Дата выпуска','datetime',NULL,NULL),"
        "('frequency','Частота','real',1,NULL),"
        "('socket','Сокет','enum',NULL,1)",
        "INSERT INTO category_parameters(category_id,parameter_id,priority,is_required,min_value,max_value) "
        "VALUES (2,3,7,true,0,100)",
        "INSERT INTO product_parameter_values(product_id,parameter_id,val_real) VALUES (1,3,12.5)",
        "INSERT INTO specifications(name,value,enum_value_id,unit_id,custom_unit_full_name,custom_unit_short_name) VALUES "
        "('Ядра','8',NULL,NULL,NULL,NULL),"
        "('Дата выпуска','2025-01-02T03:04:05',NULL,NULL,NULL,NULL),"
        "('Частота','12.5',NULL,1,NULL,NULL),"
        "('Сокет',NULL,2,NULL,NULL,NULL),"
        "('Цвет','чёрный',NULL,NULL,NULL,NULL),"
        "('Мощность','65.5',NULL,NULL,'ватт','Вт'),"
        "('TDP','88',NULL,NULL,'ватт','Вт')",
        "INSERT INTO product_specifications(product_id,specification_id) VALUES "
        "(1,1),(1,2),(1,3),(1,4),(1,5),(1,6),(2,7)",
    ]
    for statement in statements:
        _query(database, statement)
    existing_value = _query(database, "SELECT * FROM product_parameter_values")[0]

    command.upgrade(config, "head")

    assert _query(database, "SELECT version_num FROM alembic_version")[0][0] == ScriptDirectory.from_config(config).get_current_head()
    assert tuple(_query(database, "SELECT to_regclass('public.specifications'),to_regclass('public.product_specifications')")[0]) == (None, None)
    values = _query(database, """
        SELECT v.id,p.code,v.val_real,v.val_int,v.val_str,v.val_datetime,v.enum_value_id
        FROM product_parameter_values v JOIN parameters p ON p.id=v.parameter_id
        ORDER BY p.code,v.id
    """)
    by_code = {row["code"]: row for row in values}
    assert len(values) == 7
    assert by_code["cores"]["val_int"] == 8
    assert by_code["released"]["val_datetime"].isoformat() == "2025-01-02T03:04:05"
    assert by_code["frequency"]["id"] == existing_value["id"]
    assert by_code["frequency"]["val_real"] == existing_value["val_real"]
    assert by_code["socket"]["enum_value_id"] == 2
    assert by_code["legacy_spec_5"]["val_str"] == "чёрный"
    assert by_code["legacy_spec_6"]["val_real"] == 65.5
    assert by_code["legacy_spec_7"]["val_real"] == 88
    assert _query(database, "SELECT count(*) FROM measurement_units WHERE short_name='Вт'")[0][0] == 1
    assignments = _query(database, """
        SELECT c.parameter_id,c.priority,c.is_required,c.min_value,c.max_value
        FROM category_parameters c JOIN parameters p ON p.id=c.parameter_id
        ORDER BY p.code
    """)
    assert len(assignments) == 7
    frequency_assignment = next(row for row in assignments if row["parameter_id"] == 3)
    assert frequency_assignment["priority"] == 7 and frequency_assignment["is_required"] is True
    assert all(
        row["parameter_id"] == 3 or (
            row["priority"] == 1000 and row["is_required"] is False
            and row["min_value"] is None and row["max_value"] is None
        ) for row in assignments
    )
    after = _snapshot(database)
    command.check(config)

    command.downgrade(config, "0005")
    after_0005 = _snapshot(database)
    command.downgrade(config, "0004")
    typed_tables = set(after_0005) - {"specifications", "product_specifications"}
    assert {name: rows for name, rows in _snapshot(database).items() if name in typed_tables} == {
        name: rows for name, rows in after_0005.items() if name in typed_tables
    }
    assert _query(database, "SELECT count(*) FROM specifications")[0][0] == 0
    assert _query(database, "SELECT count(*) FROM product_specifications")[0][0] == 0

    command.upgrade(config, "head")
    assert _snapshot(database) == after


@pytest.mark.parametrize("conflict", ["orphan", "different_value", "datetime_precision"])
def test_specification_transfer_conflict_rolls_back_entire_migration(migration_database, conflict):
    database, config = migration_database
    command.upgrade(config, "0004")
    _query(database, "INSERT INTO products(name,category_id,price) VALUES ('Товар',1,10)")
    if conflict == "different_value":
        for statement in [
            "INSERT INTO parameters(code,name,parameter_type) VALUES ('frequency','Частота','real')",
            "INSERT INTO category_parameters(category_id,parameter_id) VALUES (1,1)",
            "INSERT INTO product_parameter_values(product_id,parameter_id,val_real) VALUES (1,1,13)",
            "INSERT INTO specifications(name,value) VALUES ('Частота','12.5')",
            "INSERT INTO product_specifications VALUES (1,1)",
        ]:
            _query(database, statement)
    elif conflict == "datetime_precision":
        for statement in [
            "INSERT INTO parameters(code,name,parameter_type) VALUES ('released','Дата','datetime')",
            "INSERT INTO specifications(name,value) VALUES ('Дата','2026-11-07T12:00:00.1234567')",
            "INSERT INTO product_specifications VALUES (1,1)",
        ]:
            _query(database, statement)
    else:
        _query(database, "INSERT INTO specifications(name,value) VALUES ('Цвет','чёрный')")
    before = _snapshot(database)

    expected = {"different_value": "different_product_values", "orphan": "orphan_specification", "datetime_precision": "invalid_value"}[conflict]
    with pytest.raises(CommandError, match=expected):
        command.upgrade(config, "head")

    assert _snapshot(database) == before
    assert _query(database, "SELECT version_num FROM alembic_version")[0][0] == "0004"


def test_specification_aliases_reuse_one_assignment_and_value(migration_database):
    database, config = migration_database
    command.upgrade(config, "0004")
    for statement in [
        "INSERT INTO products(name,category_id,price) VALUES ('Товар',1,10)",
        "INSERT INTO parameters(code,name,parameter_type) VALUES ('cores','Ядра','integer')",
        "INSERT INTO specifications(name,value) VALUES ('Ядра','8'),('cores','8')",
        "INSERT INTO product_specifications VALUES (1,1),(1,2)",
    ]:
        _query(database, statement)
    command.upgrade(config, "head")
    assert _query(database, "SELECT count(*) FROM category_parameters")[0][0] == 1
    assert _query(database, "SELECT val_int FROM product_parameter_values")[0][0] == 8
    assert _query(database, "SELECT count(*) FROM product_parameter_values")[0][0] == 1
    command.check(config)


def test_original_database_can_be_adopted_and_upgraded_to_typed_catalog(migration_database):
    database, config = migration_database
    _create_existing_database(database, config)
    config.cmd_opts = Namespace(x=["adopt_existing=true"])
    command.upgrade(config, "head")
    assert _query(database, "SELECT version_num FROM alembic_version")[0][0] == ScriptDirectory.from_config(config).get_current_head()
    assert _query(database, "SELECT val_int FROM product_parameter_values WHERE parameter_id=1")[0][0] == 8
    assert _query(database, "SELECT enum_value_id FROM product_parameter_values WHERE parameter_id<>1")[0][0] == 1
    assert _query(database, "SELECT name FROM products")[0][0] == "Процессор"
    assert _query(database, "SELECT status FROM products")[0][0] == "draft"
    assert _query(database, "SELECT count(*) FROM parameters")[0][0] == 2
    command.check(config)


def test_bom_foundation_preserves_products_and_enforces_constraints(migration_database):
    database, config = migration_database
    command.upgrade(config, "0005")
    _query(database, "INSERT INTO measurement_units(full_name,short_name) VALUES ('Штуки','шт')")
    _query(database, """
        INSERT INTO products(name,category_id,price,quantity)
        VALUES ('Игровой компьютер',1,149610,1),('Процессор',1,22990,10)
    """)
    _query(database, "INSERT INTO parameters(code,name,parameter_type) VALUES ('cores','Ядра','integer')")
    _query(database, "INSERT INTO category_parameters(category_id,parameter_id) VALUES (1,1)")
    _query(database, "INSERT INTO product_parameter_values(product_id,parameter_id,val_int) VALUES (2,1,8)")
    before_upgrade = _snapshot(database)
    original_products = _query(
        database, "SELECT id,name,category_id,price,quantity,status FROM products ORDER BY id",
    )

    command.upgrade(config, "head")

    after_upgrade = _snapshot(database)
    for table, rows in before_upgrade.items():
        if table not in {"products", "measurement_units", "catalog_write_guard"}:
            assert after_upgrade[table] == rows
    assert _query(database, "SELECT count(*) FROM measurement_units WHERE short_name='ч'")[0][0] == 1
    head = ScriptDirectory.from_config(config).get_current_head()
    assert head == "0006"
    assert _query(database, "SELECT version_num FROM alembic_version")[0][0] == head
    assert [dict(row) for row in _query(database, "SELECT product_kind FROM products ORDER BY id")] == [
        {"product_kind": "component"}, {"product_kind": "component"},
    ]
    assert _query(
        database, "SELECT id,name,category_id,price,quantity,status FROM products ORDER BY id",
    ) == original_products
    _query(database, """
        INSERT INTO product_versions(product_id,version_number,status,approved_at)
        VALUES (1,1,'approved',now()),(2,1,'draft',NULL)
    """)
    _query(database, """
        INSERT INTO bom_items(parent_version_id,component_version_id,quantity,for_quantity,unit_id,position)
        VALUES (1,2,2.5,1,1,10)
    """)
    _query(database, """
        INSERT INTO specification_changes(product_version_id,description,reason,operations)
        VALUES (1,'Добавлен процессор','Начальная спецификация','[{"operation":"add","component_version_id":2}]')
    """)
    item = _query(database, "SELECT quantity,for_quantity,is_base FROM bom_items")[0]
    assert str(item["quantity"]) == "2.500000"
    assert str(item["for_quantity"]) == "1.000000"
    assert item["is_base"] is False
    assert _query(database, """
        SELECT operations->0->>'operation' AS operation FROM specification_changes
    """)[0][0] == "add"
    command.check(config)

    before_repeat = _snapshot(database)
    command.upgrade(config, "head")
    assert _snapshot(database) == before_repeat

    invalid_statements = [
        "INSERT INTO products(name,category_id,price,product_kind) VALUES ('Ошибка',1,1,'unknown')",
        "INSERT INTO product_versions(product_id,version_number,status,approved_at) VALUES (1,2,'draft',now())",
        "INSERT INTO bom_items(parent_version_id,component_version_id,quantity,unit_id,position) VALUES (1,2,-1,1,20)",
        "INSERT INTO bom_items(parent_version_id,component_version_id,quantity,for_quantity,unit_id,position) VALUES (1,2,1,0,1,20)",
        "INSERT INTO bom_items(parent_version_id,component_version_id,quantity,for_quantity,unit_id,position) VALUES (1,2,1,-1,1,20)",
        "INSERT INTO bom_items(parent_version_id,component_version_id,quantity,unit_id,position) VALUES (1,1,1,1,20)",
        "INSERT INTO specification_changes(product_version_id,description,reason) VALUES (1,' ','Причина')",
    ]
    for statement in invalid_statements:
        with pytest.raises(CheckViolationError):
            _query(database, statement)
    with pytest.raises(UniqueViolationError):
        _query(database, """
            INSERT INTO bom_items(parent_version_id,component_version_id,quantity,unit_id,position)
            VALUES (1,2,1,1,20)
        """)

    command.downgrade(config, "0005")
    assert _query(database, """
        SELECT to_regclass('public.product_versions'),to_regclass('public.bom_items'),
               to_regclass('public.specification_changes')
    """)[0][:] == (None, None, None)
    assert _query(
        database, "SELECT id,name,category_id,price,quantity,status FROM products ORDER BY id",
    ) == original_products
    command.upgrade(config, "head")
    command.check(config)
