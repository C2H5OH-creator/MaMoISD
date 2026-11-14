import asyncpg
import pytest
from alembic import command
from sqlalchemy.exc import DBAPIError

from src.tests.db_support import _drop_column, _query, _snapshot


@pytest.fixture(autouse=True)
def clean_database():
    yield


def seed(database):
    _query(database,"INSERT INTO products(name,category_id,price) VALUES ('Сборка',1,999),('SSD',1,100)")
    _query(database,"INSERT INTO product_versions(product_id,version_number) VALUES (1,1),(2,1)")
    unit = _query(database,"SELECT id FROM measurement_units WHERE short_name='ч'")[0][0]
    _query(database,f"INSERT INTO bom_items(parent_version_id,component_version_id,quantity,unit_id) VALUES (1,2,2,{unit})")


def test_snapshot_migration_preserves_data_repeat_and_downgrade(migration_database):
    database, config = migration_database
    command.upgrade(config,'0007')
    seed(database)
    _query(database,"UPDATE product_versions SET status='approved',approved_at=now() WHERE id=2")
    _query(database,"UPDATE product_versions SET status='approved',approved_at=now() WHERE id=1")
    before = _snapshot(database)
    command.upgrade(config,'head')
    after = _snapshot(database)
    for table in before:
        if table not in ('product_versions','products'):
            assert after[table] == before[table], table
    assert _drop_column(after['products'], 'typical_process_id') == _drop_column(before['products'], 'typical_process_id')
    assert _query(database,"SELECT to_jsonb(v)-'source_version_id'-'snapshot' AS row FROM product_versions v ORDER BY (to_jsonb(v)-'source_version_id'-'snapshot')::text") == before['product_versions']
    assert _query(database,"SELECT snapshot->'product'->>'price' FROM product_versions WHERE id=2")[0][0] == '100.00'
    assert _query(database,"SELECT jsonb_array_length(snapshot->'items') FROM product_versions WHERE id=1")[0][0] == 1
    command.check(config)
    command.upgrade(config,'head')
    assert _snapshot(database) == after
    command.downgrade(config,'0007')
    assert _snapshot(database) == before
    command.upgrade(config,'head')
    assert _snapshot(database) == after
    command.check(config)


def test_old_approved_with_draft_component_is_rejected_atomically(migration_database):
    database, config = migration_database
    command.upgrade(config,'0007')
    seed(database)
    _query(database,"UPDATE product_versions SET status='approved',approved_at=now() WHERE id=1")
    before = _snapshot(database)
    with pytest.raises(DBAPIError,match='сначала утвердите компоненты'):
        command.upgrade(config,'head')
    assert _snapshot(database) == before
    assert _query(database,"SELECT version_num FROM alembic_version")[0][0] == '0007'
    assert not _query(database,"SELECT 1 FROM information_schema.columns WHERE table_name='product_versions' AND column_name='snapshot'")
    _query(database,"UPDATE product_versions SET status='approved',approved_at=now() WHERE id=2")
    command.upgrade(config,'head')
    command.check(config)


def test_direct_sql_cannot_forge_snapshot_source_or_rewrite_history(migration_database):
    database, config = migration_database
    command.upgrade(config,'head')
    seed(database)
    before = _snapshot(database)
    for statement in [
        "UPDATE product_versions SET status='approved',approved_at=now() WHERE id=1",
        "UPDATE product_versions SET snapshot='{}'::jsonb WHERE id=1",
        "INSERT INTO product_versions(product_id,version_number,source_version_id) VALUES (1,2,2)",
        "INSERT INTO product_versions(product_id,version_number,source_version_id) VALUES (1,2,1)",
    ]:
        with pytest.raises(asyncpg.CheckViolationError):
            _query(database,statement)
        assert _snapshot(database) == before
    _query(database,"UPDATE product_versions SET status='approved',approved_at=now() WHERE id=2")
    _query(database,"UPDATE product_versions SET status='approved',approved_at=now() WHERE id=1")
    _query(database,"INSERT INTO specification_changes(product_version_id,description,reason,operations) VALUES (1,'Примечание','Проверка','[{\"operation\":\"note\"}]')")
    before = _snapshot(database)
    for statement in [
        "UPDATE product_versions SET snapshot='{}'::jsonb WHERE id=1",
        "UPDATE specification_changes SET reason='Другая причина' WHERE id=1",
        "DELETE FROM specification_changes WHERE id=1",
        "INSERT INTO product_versions(product_id,version_number,source_version_id) VALUES (2,2,1)",
    ]:
        with pytest.raises(asyncpg.CheckViolationError):
            _query(database,statement)
        assert _snapshot(database) == before
