"""Прямые SQL-записи, миграция и гонки BOM на отдельных БД."""
import asyncio

import asyncpg
import pytest
from alembic import command
from sqlalchemy.exc import DBAPIError

from src.tests.db_support import _connect, _query, _snapshot


@pytest.fixture(autouse=True)
def clean_database():
    yield


def seed(database):
    _query(database, "INSERT INTO products(name,category_id,price) VALUES ('A',1,1),('B',1,1),('C',1,1)")
    _query(database, "INSERT INTO product_versions(product_id,version_number) VALUES (1,1),(2,1),(3,1),(1,2),(2,2)")
    return _query(database, "SELECT id FROM measurement_units WHERE short_name='ч'")[0][0]


def edge(parent, component, unit, position=0):
    return f"INSERT INTO bom_items(parent_version_id,component_version_id,quantity,unit_id,position) VALUES ({parent},{component},1,{unit},{position})"


def test_direct_sql_cycles_duplicates_and_approved_immutability(migration_database):
    database, config = migration_database
    command.upgrade(config, "head")
    unit = seed(database)
    _query(database, edge(1, 2, unit))
    _query(database, edge(2, 3, unit))
    before = _snapshot(database)
    for sql in [edge(3, 1, unit), edge(1, 4, unit, 10), edge(1, 5, unit, 10),
                "UPDATE product_versions SET product_id=3 WHERE id=1"]:
        with pytest.raises(asyncpg.CheckViolationError):
            _query(database, sql)
        assert _snapshot(database) == before
    _query(database, "UPDATE product_versions SET status='approved',approved_at=now() WHERE id=3")
    _query(database, "UPDATE product_versions SET status='approved',approved_at=now() WHERE id=2")
    _query(database, "UPDATE product_versions SET status='approved',approved_at=now() WHERE id=1")
    before = _snapshot(database)
    for sql in [edge(1, 3, unit, 10), "DELETE FROM bom_items WHERE parent_version_id=1",
                "UPDATE bom_items SET quantity=2 WHERE parent_version_id=1",
                "UPDATE bom_items SET parent_version_id=4 WHERE parent_version_id=1",
                "DELETE FROM product_versions WHERE id=1",
                "UPDATE product_versions SET status='draft',approved_at=NULL WHERE id=1",
                "INSERT INTO product_versions(product_id,version_number,status,approved_at) VALUES (3,2,'approved',now())"]:
        with pytest.raises(asyncpg.CheckViolationError):
            _query(database, sql)
        assert _snapshot(database) == before
    command.check(config)


@pytest.mark.parametrize("isolation", ["read_committed", "repeatable_read"])
def test_parallel_sql_bom_cycle_is_rejected(migration_database, isolation):
    database, config = migration_database
    command.upgrade(config, "head")
    unit = seed(database)

    async def race():
        ready = asyncio.Event()
        waiting = 0

        async def writer(sql):
            nonlocal waiting
            connection = await _connect(database)
            try:
                async with connection.transaction(isolation=isolation):
                    await connection.fetchval("SELECT count(*) FROM bom_items")
                    waiting += 1
                    if waiting == 2:
                        ready.set()
                    await ready.wait()
                    await connection.execute(sql)
                return "ok"
            except asyncpg.PostgresError as error:
                return error.sqlstate
            finally:
                await connection.close()
        return await asyncio.wait_for(asyncio.gather(writer(edge(1, 2, unit)),
                                                      writer(edge(2, 1, unit))), timeout=15)
    results = asyncio.run(race())
    assert results.count("ok") == 1, results
    assert next(value for value in results if value != "ok") in {"23514", "40001", "40P01"}
    assert _query(database, "SELECT count(*) FROM bom_items")[0][0] == 1
    _query(database, "SELECT mispris_validate_bom()")


def test_bom_integrity_migration_preserves_data_and_downgrades(migration_database):
    database, config = migration_database
    command.upgrade(config, "0006")
    unit = seed(database)
    _query(database, edge(1, 2, unit))
    before = _snapshot(database)
    command.upgrade(config, "0007")
    assert _snapshot(database) == before
    command.upgrade(config, "0007")
    assert _snapshot(database) == before
    command.downgrade(config, "0006")
    assert _snapshot(database) == before
    # После downgrade запрета циклов больше нет; upgrade обязан отклонить старый цикл атомарно.
    _query(database, edge(2, 1, unit))
    before = _snapshot(database)
    with pytest.raises(DBAPIError, match="цикл"):
        command.upgrade(config, "0007")
    assert _snapshot(database) == before
    assert _query(database, "SELECT version_num FROM alembic_version")[0][0] == "0006"
    assert _query(database, "SELECT to_regprocedure('mispris_validate_bom()')")[0][0] is None


def test_api_cannot_edit_approved_version(migration_database):
    # Отдельный процесс TestClient использует временную БД с утверждённым составом.
    from src.tests.test_migrations import _api_process

    database, config = migration_database
    command.upgrade(config, "head")
    unit = seed(database)
    _query(database, edge(1, 2, unit))
    _query(database, "UPDATE product_versions SET status='approved',approved_at=now() WHERE id=2")
    _query(database, "UPDATE product_versions SET status='approved',approved_at=now() WHERE id=1")
    before = _snapshot(database)
    result = _api_process(database, f'''
with TestClient(app) as client:
    login = client.post('/auth/login', json={{'username':'test_admin','password':'test_admin_password'}})
    headers = {{'Authorization': 'Bearer ' + login.json()['access_token']}}
    body = {{'component_version_id':3,'quantity':'2','unit_id':{unit},'position':10,'reason':'Изменение'}}
    for method,url,payload in [
        ('POST','/database/bom-items',dict(body,parent_version_id=1)),
        ('PATCH','/database/bom-items/1',body),
        ('DELETE','/database/bom-items/1',{{'reason':'Удаление'}}),
    ]:
        response = client.request(method,url,json=payload,headers=headers)
        assert response.status_code == 400, response.text
    assert len(client.get('/database/product-versions/1/items').json()) == 1
    assert client.get('/database/product-versions/1/changes').json() == []
''')
    assert result.returncode == 0, result.stdout + result.stderr
    assert _snapshot(database) == before
