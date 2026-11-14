"""Миграция и защита конфигураций при обходе API."""
import json

import asyncpg
import pytest
from alembic import command

from src.tests.db_support import _query, _snapshot


@pytest.fixture(autouse=True)
def clean_database():
    yield


def test_configuration_migration_and_direct_sql_guards(migration_database):
    database,config=migration_database
    command.upgrade(config,'0009')
    unit=_query(database,"SELECT id FROM measurement_units WHERE short_name='ч'")[0][0]
    for sql in [
        "INSERT INTO products(name,category_id,price) VALUES ('Типовое изделие',1,999),('Деталь',1,10)",
        "INSERT INTO product_versions(product_id,version_number) VALUES (1,1),(2,1)",
        f"INSERT INTO bom_items(parent_version_id,component_version_id,quantity,unit_id) VALUES (1,2,2,{unit})",
        "UPDATE product_versions SET status='approved',approved_at=now() WHERE id=2",
        "UPDATE product_versions SET status='approved',approved_at=now() WHERE id=1",
    ]:
        _query(database,sql)
    before=_snapshot(database)
    command.upgrade(config,'0010')
    after=_snapshot(database)
    assert all(after[table]==rows for table,rows in before.items())
    parameters=[dict(code='mode',name='Режим',type='enum',values=['std','turbo'])]
    rules=[dict(action='forbid',when=[dict(parameter='mode',operator='eq',value='turbo')],message='Запрет turbo')]
    template_sql="INSERT INTO configuration_templates(product_version_id,name,parameters,rules) VALUES (1,$1,$2::jsonb,$3::jsonb) RETURNING id"
    template=_query(database,template_sql,'Шаблон',json.dumps(parameters),json.dumps(rules))[0][0]
    variant_sql="INSERT INTO configuration_variants(template_id,name,configuration) VALUES ($1,$2,$3::jsonb) RETURNING snapshot"
    snapshot=json.loads(_query(database,variant_sql,template,'Стандарт',json.dumps({'mode':'std'}))[0][0])
    assert len(snapshot['items'])==1 and snapshot['items'][0]['quantity']=='2.000000'
    frozen=_snapshot(database)
    for sql,args in [
        ("UPDATE configuration_templates SET rules='[]'::jsonb",()),
        ("DELETE FROM configuration_templates",()),
        ("UPDATE configuration_variants SET configuration='{}'::jsonb",()),
        ("UPDATE configuration_variants SET snapshot='{}'::jsonb",()),
        ("DELETE FROM configuration_variants",()),
        (variant_sql,(template,'Запрет',json.dumps({'mode':'turbo'}))),
        (variant_sql,(template,'Неизвестный параметр',json.dumps({'mode':'std','extra':'x'}))),
        (variant_sql,(template,'Неверный тип',json.dumps({'mode':1}))),
        ("INSERT INTO configuration_variants(template_id,name,configuration,snapshot) VALUES ($1,'Подмена','{\"mode\":\"std\"}','{}')",(template,)),
        (template_sql,('Неизвестное поле',json.dumps(parameters),json.dumps([dict(action='exclude',bom_item_id=1,when=[],sql='bad')]))),
        (template_sql,('Вне дерева',json.dumps(parameters),json.dumps([dict(action='include',bom_item_id=999999,when=[])]))),
    ]:
        with pytest.raises(asyncpg.CheckViolationError):
            _query(database,sql,*args)
        assert _snapshot(database)==frozen
    command.upgrade(config,'0010')
    assert _snapshot(database)==frozen
    command.downgrade(config,'0009')
    downgraded=_snapshot(database)
    assert all(downgraded[table]==frozen[table] for table in before)
    assert _query(database,"SELECT to_regprocedure('mispris_build_configuration(integer,jsonb)')")[0][0] is None
    command.upgrade(config,'0010')


def test_quantity_rules_migration_and_downgrade_safety(migration_database):
    database, config = migration_database
    command.upgrade(config, '0011')
    unit = _query(database, "SELECT id FROM measurement_units WHERE short_name='ч'")[0][0]
    for sql in [
        "INSERT INTO products(name,category_id,price) VALUES ('Изделие',1,10),('Деталь',1,1)",
        "INSERT INTO product_versions(product_id,version_number) VALUES (1,1),(2,1)",
        f"INSERT INTO bom_items(parent_version_id,component_version_id,quantity,unit_id) VALUES (1,2,1,{unit})",
        "UPDATE product_versions SET status='approved' WHERE id=2",
        "UPDATE product_versions SET status='approved' WHERE id=1",
    ]:
        _query(database, sql)
    parameters = [{'code': 'size', 'name': 'Размер', 'type': 'enum', 'values': ['S', 'L']}]
    rules = [{'action': 'quantity', 'bom_item_id': 1, 'quantity': quantity,
              'when': [{'parameter': 'size', 'operator': 'eq', 'value': value}]}
             for value, quantity in [('S', '2'), ('L', '6')]]
    insert = "INSERT INTO configuration_templates(product_version_id,name,parameters,rules) VALUES (1,'Шаблон',$1::jsonb,$2::jsonb)"
    with pytest.raises(asyncpg.CheckViolationError):
        _query(database, insert, json.dumps(parameters), json.dumps(rules))
    command.upgrade(config, 'head')
    command.downgrade(config, '0011')
    with pytest.raises(asyncpg.CheckViolationError):
        _query(database, insert, json.dumps(parameters), json.dumps(rules))
    command.upgrade(config, 'head')
    _query(database, insert, json.dumps(parameters), json.dumps(rules))
    result = _query(database, "SELECT mispris_cfg_item_quantity($1::jsonb,$2::jsonb,$3::jsonb,1,1)",
                    json.dumps(rules), json.dumps(parameters), json.dumps({'size': 'L'}))
    assert result[0][0] == 6
    head = _query(database, 'SELECT version_num FROM alembic_version')[0][0]
    with pytest.raises(Exception, match='Откат невозможен'):
        command.downgrade(config, '0011')
    assert _query(database, 'SELECT version_num FROM alembic_version')[0][0] == head
