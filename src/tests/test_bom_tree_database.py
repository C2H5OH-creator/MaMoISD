"""Чтение утверждённых версий и полных снимков модификаций без API их создания."""
from alembic import command
import pytest

from src.tests.db_support import _query, _snapshot
from src.tests.test_migrations import _api_process


@pytest.fixture(autouse=True)
def clean_database():
    yield


def test_find_bom_prefers_approved_and_reads_modification_snapshot_once(migration_database):
    database, config = migration_database
    command.upgrade(config, 'head')
    _query(database, "INSERT INTO products(name,category_id,price) VALUES ('База',1,100),('Компонент',1,3),('Модификация',1,200)")
    _query(database, "INSERT INTO product_versions(product_id,version_number) VALUES (1,1),(2,1),(1,2)")
    unit = _query(database, "SELECT id FROM measurement_units WHERE short_name='ч'")[0][0]
    _query(database, f"INSERT INTO bom_items(parent_version_id,component_version_id,quantity,unit_id) VALUES (1,2,2,{unit}),(3,2,10,{unit})")
    _query(database, "UPDATE product_versions SET status='approved',approved_at=now() WHERE id=2")
    _query(database, "UPDATE product_versions SET status='approved',approved_at=now() WHERE id=1")
    _query(database, "INSERT INTO product_versions(product_id,version_number,base_version_id) VALUES (3,1,1)")
    _query(database, f"INSERT INTO bom_items(parent_version_id,component_version_id,quantity,unit_id,is_base) VALUES (4,2,2,{unit},true)")
    before = _snapshot(database)
    # Заодно проверяем, что FIND_BOM не пытается брать блокировку записи или чинить данные.
    result = _api_process(database, '''
from decimal import Decimal
import src.db.engine as engine
from sqlalchemy.ext.asyncio import create_async_engine
engine._engine = create_async_engine(engine.build_database_url(), connect_args={'server_settings': {'default_transaction_read_only': 'on'}})
with TestClient(app) as client:
    response = client.get('/database/products/1/bom')
    assert response.status_code == 200, response.text
    rows = response.json()
    assert len(rows) == 1 and rows[0]['root_version_id'] == 1
    assert Decimal(rows[0]['calculated_quantity']) == 2
    rows = client.get('/database/products/1/bom?version_id=3').json()
    assert rows[0]['root_version_id'] == 3 and Decimal(rows[0]['calculated_quantity']) == 10
    response = client.get('/database/products/3/bom')
    assert response.status_code == 200, response.text
    rows = response.json()
    assert len(rows) == 1 and rows[0]['is_base'] is True
    assert Decimal(rows[0]['calculated_quantity']) == 2
    assert Decimal(rows[0]['line_cost']) == 6
''')
    assert result.returncode == 0, result.stdout + result.stderr
    assert _snapshot(database) == before


def test_calculation_of_approved_version_is_repeatable_and_read_only(migration_database):
    database, config = migration_database
    command.upgrade(config, 'head')
    _query(database, "INSERT INTO products(name,category_id,price) VALUES ('A',1,999),('B',1,3),('C',1,7)")
    _query(database, "INSERT INTO product_versions(product_id,version_number) VALUES (1,1),(2,1),(3,1)")
    unit = _query(database, "SELECT id FROM measurement_units WHERE short_name='ч'")[0][0]
    _query(database, f"INSERT INTO bom_items(parent_version_id,component_version_id,quantity,unit_id) VALUES (1,2,2,{unit})")
    _query(database, "UPDATE product_versions SET status='approved',approved_at=now() WHERE id=2")
    _query(database, "UPDATE product_versions SET status='approved',approved_at=now() WHERE id=1")
    _query(database, "INSERT INTO product_versions(product_id,version_number) VALUES (1,2)")
    _query(database, f"INSERT INTO bom_items(parent_version_id,component_version_id,quantity,unit_id) VALUES (4,3,3,{unit})")
    before = _snapshot(database)
    result = _api_process(database, '''
from decimal import Decimal
import src.db.engine as engine
from sqlalchemy.ext.asyncio import create_async_engine
engine._engine = create_async_engine(engine.build_database_url(), connect_args={'server_settings': {'default_transaction_read_only': 'on'}})
with TestClient(app) as client:
    url = '/database/products/1/bom/calculate'
    payload = {'production_quantity':'3', 'version_id':1}
    response = client.post(url,json=payload)
    assert response.status_code == 200, response.text
    result = response.json()
    assert Decimal(result['total_cost']) == 18
    assert result['version_id'] == 1 and Decimal(result['items'][0]['quantity']) == 6
    assert client.post(url,json=payload).json() == result
    assert client.post(url,json={'production_quantity':'3'}).json() == result
    assert Decimal(client.post(url,json={'version_id':4}).json()['total_cost']) == 21
''')
    assert result.returncode == 0, result.stdout + result.stderr
    assert _snapshot(database) == before
