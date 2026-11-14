import asyncio

import asyncpg
import pytest
from alembic import command
from alembic.util import CommandError
from sqlalchemy.exc import DBAPIError

from src.tests.db_support import _connect, _query, _snapshot


@pytest.fixture(autouse=True)
def clean_database():
    yield


def _seed(database):
    for statement in [
        "INSERT INTO categories(name,parent_id,code) VALUES ('А',1,'A'),('Б',1,'B')",
        "INSERT INTO categories(name,parent_id,code) VALUES ('Потомок',2,'CHILD')",
        "INSERT INTO parameters(code,name,parameter_type) VALUES ('cores','Ядра','integer')",
        "INSERT INTO category_parameters(category_id,parameter_id,min_value,max_value) VALUES (2,1,1,128)",
        "INSERT INTO products(name,category_id,price,quantity) VALUES ('Процессор',2,12.34,7)",
        "INSERT INTO product_parameter_values(product_id,parameter_id,val_int) VALUES (1,1,8)",
    ]:
        _query(database, statement)


def test_direct_sql_cannot_bypass_catalog_integrity(migration_database):
    database, config = migration_database
    command.upgrade(config, "head")
    _seed(database)
    before = _snapshot(database)
    for statement in [
        "DELETE FROM categories WHERE id=1",
        "UPDATE categories SET code='OTHER' WHERE id=1",
        "UPDATE categories SET parent_id=4 WHERE id=2",
        "INSERT INTO categories(name,parent_id,code) VALUES ('Дубликат',1,'a')",
        "INSERT INTO products(name,category_id,price,quantity) VALUES ('процессор',2,1,0)",
        "UPDATE parameters SET parameter_type='string' WHERE id=1",
        "UPDATE category_parameters SET min_value=16 WHERE category_id=2",
        "UPDATE product_parameter_values SET val_int=NULL,val_str='не число' WHERE product_id=1",
        "UPDATE products SET category_id=3 WHERE id=1",
        "DELETE FROM category_parameters WHERE category_id=2",
        "UPDATE product_parameter_values SET val_int=NULL,val_real='NaN' WHERE product_id=1",
    ]:
        with pytest.raises(asyncpg.PostgresError) as error:
            _query(database, statement)
        assert error.value.sqlstate in {"23514", "23505"}, statement
        assert _snapshot(database) == before, statement


def test_required_values_can_be_changed_atomically_with_deferred_constraints(migration_database):
    database, config = migration_database
    command.upgrade(config, "head")
    _seed(database)
    _query(database, "UPDATE category_parameters SET is_required=true WHERE category_id=2")
    _query(database, "UPDATE products SET status='active' WHERE id=1")

    async def replace_value():
        connection = await _connect(database)
        try:
            async with connection.transaction():
                await connection.execute("DELETE FROM product_parameter_values WHERE product_id=1")
                await connection.execute("INSERT INTO product_parameter_values(product_id,parameter_id,val_int) VALUES (1,1,16)")
        finally:
            await connection.close()
    asyncio.run(replace_value())
    assert _query(database, "SELECT val_int FROM product_parameter_values WHERE product_id=1")[0][0] == 16
    assert _query(database, "SELECT status FROM products WHERE id=1")[0][0] == "active"


def test_integrity_upgrade_and_downgrade_preserve_existing_values(migration_database):
    database, config = migration_database
    command.upgrade(config, "0002")
    _seed(database)
    # 0006 сохраняет существующий час; downgrade также не удаляет его.
    _query(database, "INSERT INTO measurement_units(full_name,short_name,description) VALUES ('Час','ч','Существующая единица')")
    before = _snapshot(database)
    command.upgrade(config, "head")
    after = _snapshot(database)
    for table in before:
        if table not in {"products", "specifications", "product_specifications"}:
            assert after[table] == before[table], table
    assert _query(database, "SELECT to_jsonb(p)-'status'-'product_kind'-'typical_process_id' AS row FROM products p ORDER BY (to_jsonb(p)-'status'-'product_kind'-'typical_process_id')::text") == before["products"]
    assert _query(database, "SELECT status FROM products")[0][0] == "draft"
    command.check(config)
    command.downgrade(config, "0002")
    assert _snapshot(database) == before


@pytest.mark.parametrize("invalid", ["duplicates", "wrong_type"])
def test_integrity_migration_rejects_bad_existing_data_without_repairs(migration_database, invalid):
    database, config = migration_database
    command.upgrade(config, "0002")
    _seed(database)
    if invalid == "duplicates":
        _query(database, "INSERT INTO products(name,category_id,price,quantity) VALUES ('процессор',2,1,0)")
        exception = CommandError
    else:
        _query(database, "UPDATE product_parameter_values SET val_int=NULL,val_str='ошибка' WHERE product_id=1")
        exception = DBAPIError
    before = _snapshot(database)
    with pytest.raises(exception):
        command.upgrade(config, "head")
    assert _snapshot(database) == before
    assert _query(database, "SELECT version_num FROM alembic_version")[0][0] == "0002"


@pytest.mark.parametrize("isolation", ["read_committed", "repeatable_read"])
@pytest.mark.parametrize("graph", ["categories", "enumerations"])
def test_concurrent_graph_updates_cannot_create_cycles(migration_database, graph, isolation):
    database, config = migration_database
    command.upgrade(config, "head")
    _seed(database)
    if graph == "categories":
        statements = ["UPDATE categories SET parent_id=3 WHERE id=2", "UPDATE categories SET parent_id=2 WHERE id=3"]
    else:
        _query(database, "INSERT INTO enumerations(name) VALUES ('Первое'),('Второе')")
        statements = ["INSERT INTO enumeration_values(enum_id,item_type,child_enum_id) VALUES (1,'enum',2)", "INSERT INTO enumeration_values(enum_id,item_type,child_enum_id) VALUES (2,'enum',1)"]

    async def race():
        ready = asyncio.Event()
        waiting = 0

        async def writer(statement):
            nonlocal waiting
            connection = await _connect(database)
            try:
                async with connection.transaction(isolation=isolation):
                    # Обе транзакции сначала читают исходный снимок.
                    await connection.fetchval("SELECT count(*) FROM categories")
                    waiting += 1
                    if waiting == 2:
                        ready.set()
                    await ready.wait()
                    await connection.execute(statement)
                return "ok"
            except asyncpg.PostgresError as error:
                return error.sqlstate
            finally:
                await connection.close()
        return await asyncio.wait_for(asyncio.gather(*(writer(sql) for sql in statements)), timeout=15)

    results = asyncio.run(race())
    assert results.count("ok") == 1, results
    assert next(value for value in results if value != "ok") in {"23514", "40001", "40P01"}
    _query(database, "SELECT mispris_validate_catalog()")
