"""Миграции проверяются на отдельных временных БД, независимо от HTTP-фикстур."""

import asyncio
import os
import subprocess
import sys
from argparse import Namespace
from uuid import uuid4

import asyncpg
import pytest
from alembic import command
from alembic.script import ScriptDirectory
from alembic.util import CommandError
from sqlalchemy.ext.asyncio import create_async_engine

from src.db.engine import build_database_url, get_postgres_creds
from src.db.migrations import get_alembic_config


@pytest.fixture(autouse=True)
def clean_database():
    # В этом модуле нельзя очищать общую БД работающего TestClient.
    yield


async def _connect(database):
    creds = get_postgres_creds()
    return await asyncpg.connect(
        user=creds["user"], password=creds["password"], host=creds["host"],
        port=int(creds["port"]), database=database,
    )


@pytest.fixture
def migration_database():
    database = f"mispris_migration_{uuid4().hex}_test"
    assert get_postgres_creds()["database"].endswith("_test")

    async def manage(create):
        assert database.startswith("mispris_migration_") and database.endswith("_test")
        connection = await _connect(get_postgres_creds()["database"])
        try:
            if create:
                await connection.execute(f'CREATE DATABASE "{database}"')
            else:
                await connection.execute(f'DROP DATABASE "{database}"')
        finally:
            await connection.close()

    asyncio.run(manage(True))
    config = get_alembic_config()
    config.attributes["database_url"] = build_database_url(database)
    try:
        yield database, config
    finally:
        asyncio.run(manage(False))


def _query(database, sql):
    async def run():
        connection = await _connect(database)
        try:
            return await connection.fetch(sql)
        finally:
            await connection.close()
    return asyncio.run(run())


def _snapshot(database):
    tables = _query(database, "SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename <> 'alembic_version' ORDER BY tablename")
    return {
        row["tablename"]: _query(
            database, f'SELECT to_jsonb(t) AS row FROM "{row["tablename"]}" t ORDER BY to_jsonb(t)::text'
        ) for row in tables
    }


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
    command.upgrade(config, "head")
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
    command.check(config)
    command.downgrade(config, "0001")
    restored = _query(database, "SELECT is_required,is_inherited,source_category_id FROM category_parameters")
    assert all(row["is_required"] == 1 and row["is_inherited"] == 0 and row["source_category_id"] is None for row in restored)
    command.upgrade(config, "head")
    assert _snapshot(database)["product_parameter_values"] == before["product_parameter_values"]
    command.check(config)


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
    _query(database, "DELETE FROM categories")
    result = _api_process(database, "with TestClient(app): pass")
    assert result.returncode != 0
    assert "единственный корень" in result.stderr
    assert _query(database, "SELECT * FROM categories") == []
