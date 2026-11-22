"""Миграция заказов с данными и ограничения при прямой записи."""
import asyncpg
import pytest
from alembic import command

from src.tests.db_support import _drop_column, _query, _snapshot


@pytest.fixture(autouse=True)
def clean_database():
    yield


def test_order_migration_preserves_data_and_guards_direct_sql(migration_database):
    database, config = migration_database
    command.upgrade(config, '0010')
    unit = _query(database, "SELECT id FROM measurement_units WHERE short_name='ч'")[0][0]
    for statement in [
        "INSERT INTO products(name,category_id,price) VALUES ('Типовой ПК',1,999),('Деталь',1,10)",
        "INSERT INTO product_versions(product_id,version_number) VALUES (1,1),(2,1)",
        f"INSERT INTO bom_items(parent_version_id,component_version_id,quantity,unit_id) VALUES (1,2,2,{unit})",
        "UPDATE product_versions SET status='approved',approved_at=now() WHERE id=2",
        "UPDATE product_versions SET status='approved',approved_at=now() WHERE id=1",
        """INSERT INTO configuration_templates(product_version_id,name,parameters,rules)
            VALUES (1,'Шаблон','[{"code":"mode","name":"Режим","type":"enum","values":["std","turbo"]}]',
            '[{"action":"forbid","when":[{"parameter":"mode","operator":"eq","value":"turbo"}],"message":"Запрет"}]')""",
        "INSERT INTO configuration_variants(template_id,name,configuration) VALUES (1,'Стандарт','{\"mode\":\"std\"}')",
    ]:
        _query(database, statement)
    before = _snapshot(database)
    command.upgrade(config, 'head')
    after = _snapshot(database)
    assert all(after[table] == rows for table, rows in before.items() if table != 'products')
    assert _drop_column(after['products'], 'typical_process_id') == _drop_column(before['products'], 'typical_process_id')
    assert after['orders'] == []
    command.check(config)
    _query(database, "INSERT INTO orders(product_id,variant_id,quantity) VALUES (1,1,3)")
    row = _query(database, "SELECT product_id,variant_id,quantity,created_at FROM orders")[0]
    assert row['product_id'] == 1 and row['variant_id'] == 1 and row['quantity'] == 3 and row['created_at']
    frozen = _snapshot(database)
    for statement in [
        "INSERT INTO orders(product_id,variant_id,quantity) VALUES (2,1,1)",
        "INSERT INTO orders(product_id,variant_id,quantity) VALUES (999999,1,1)",
        "INSERT INTO orders(product_id,variant_id,quantity) VALUES (1,999999,1)",
        "INSERT INTO orders(product_id,variant_id,quantity) VALUES (1,1,0)",
        "INSERT INTO orders(product_id,variant_id,quantity) VALUES (1,1,-1)",
        "INSERT INTO orders(product_id,variant_id,quantity) VALUES (1,1,'NaN')",
        "UPDATE orders SET quantity=2", "UPDATE orders SET variant_id=999999",
        "UPDATE orders SET created_at=now()", "DELETE FROM orders",
        "UPDATE configuration_templates SET rules='[]'", "UPDATE configuration_variants SET configuration='{\"mode\":\"turbo\"}'",
    ]:
        with pytest.raises(asyncpg.CheckViolationError):
            _query(database, statement)
        assert _snapshot(database) == frozen
    command.upgrade(config, 'head')
    assert _snapshot(database) == frozen
    command.downgrade(config, '0010')
    downgraded = _snapshot(database)
    assert 'orders' not in downgraded
    assert all(downgraded[table] == frozen[table] for table in before if table != 'products')
    assert _drop_column(downgraded['products'], 'typical_process_id') == _drop_column(frozen['products'], 'typical_process_id')
    assert _query(database, "SELECT to_regprocedure('mispris_guard_order()')")[0][0] is None
    command.upgrade(config, 'head')
    command.check(config)
