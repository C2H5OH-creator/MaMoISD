import asyncpg
import pytest
from alembic import command
from sqlalchemy.exc import DBAPIError

from src.tests.db_support import _query, _snapshot
from src.tests.test_migrations import _api_process


@pytest.fixture(autouse=True)
def clean_database():
    yield


def test_copy_failure_rolls_back_product_values_version_and_items(migration_database):
    database, config = migration_database
    command.upgrade(config,'head')
    unit = _query(database,"SELECT id FROM measurement_units WHERE short_name='ч'")[0][0]
    for statement in [
        "INSERT INTO products(name,category_id,price) VALUES ('База',1,100),('B',1,10),('C',1,20)",
        "INSERT INTO parameters(code,name,parameter_type) VALUES ('label','Модель','string')",
        "INSERT INTO category_parameters(category_id,parameter_id) VALUES (1,1)",
        "INSERT INTO product_parameter_values(product_id,parameter_id,val_str) VALUES (1,1,'Базовая модель')",
        "INSERT INTO product_versions(product_id,version_number) VALUES (1,1),(2,1),(3,1)",
        f"INSERT INTO bom_items(parent_version_id,component_version_id,quantity,unit_id,position) VALUES (1,2,1,{unit},0),(1,3,2,{unit},10)",
        "UPDATE product_versions SET status='approved',approved_at=now() WHERE id=2",
        "UPDATE product_versions SET status='approved',approved_at=now() WHERE id=3",
        "UPDATE product_versions SET status='approved',approved_at=now() WHERE id=1",
    ]:
        _query(database,statement)
    _query(database,"""CREATE FUNCTION fail_modification_copy() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
        IF NEW.component_version_id=3 AND EXISTS(SELECT 1 FROM product_versions WHERE id=NEW.parent_version_id AND base_version_id IS NOT NULL) THEN
            RAISE EXCEPTION 'Имитированная ошибка второй позиции' USING ERRCODE='23514',CONSTRAINT='ck_mispris_test_copy';
        END IF;
        RETURN NEW;
    END $$""")
    _query(database,"CREATE TRIGGER test_copy_failure BEFORE INSERT ON bom_items FOR EACH ROW EXECUTE FUNCTION fail_modification_copy()")
    before = _snapshot(database)
    result = _api_process(database,'''
with TestClient(app) as client:
    token=client.post('/auth/login',json={'username':'test_admin','password':'test_admin_password'}).json()['access_token']
    response=client.post('/database/product-versions/1/modifications',headers={'Authorization':'Bearer '+token},json={'name':'Неудачная копия','reason':'Проверка отката'})
    assert response.status_code==400,response.text
    assert 'второй позиции' in response.json()['detail']
''')
    assert result.returncode==0,result.stdout+result.stderr
    assert _snapshot(database)==before


def test_modification_migration_and_direct_sql_guards(migration_database):
    database, config = migration_database
    command.upgrade(config,'0008')
    unit = _query(database,"SELECT id FROM measurement_units WHERE short_name='ч'")[0][0]
    _query(database,"INSERT INTO products(name,category_id,price) VALUES ('A',1,100),('B',1,10),('Модификация',1,100)")
    _query(database,"INSERT INTO product_versions(product_id,version_number) VALUES (1,1),(2,1)")
    _query(database,f"INSERT INTO bom_items(parent_version_id,component_version_id,quantity,unit_id) VALUES (1,2,1,{unit})")
    _query(database,"UPDATE product_versions SET status='approved',approved_at=now() WHERE id=2")
    _query(database,"INSERT INTO product_versions(product_id,version_number,base_version_id) VALUES (3,1,1)")
    before = _snapshot(database)
    with pytest.raises(DBAPIError,match='База модификации'):
        command.upgrade(config,'head')
    assert _snapshot(database)==before
    assert _query(database,"SELECT version_num FROM alembic_version")[0][0]=='0008'
    assert _query(database,"SELECT to_regprocedure('mispris_validate_modification_links()')")[0][0] is None
    _query(database,"UPDATE product_versions SET status='approved',approved_at=now() WHERE id=1")
    before = _snapshot(database)
    command.upgrade(config,'head')
    assert _snapshot(database)==before
    command.check(config)
    command.upgrade(config,'head')
    assert _snapshot(database)==before
    for statement in [
        "INSERT INTO product_versions(product_id,version_number,base_version_id) VALUES (1,2,1)",
        "INSERT INTO product_versions(product_id,version_number) VALUES (3,2)",
        f"INSERT INTO bom_items(parent_version_id,component_version_id,quantity,unit_id,position,is_base) VALUES (3,2,1,{unit},10,true)",
    ]:
        with pytest.raises(asyncpg.CheckViolationError):
            _query(database,statement)
        assert _snapshot(database)==before
    _query(database,f"INSERT INTO bom_items(parent_version_id,component_version_id,quantity,unit_id,is_base) VALUES (3,2,1,{unit},true)")
    before_origin = _snapshot(database)
    with pytest.raises(asyncpg.CheckViolationError):
        _query(database,"UPDATE bom_items SET is_base=false WHERE parent_version_id=3")
    assert _snapshot(database)==before_origin
    _query(database,"UPDATE bom_items SET quantity=2 WHERE parent_version_id=3")
    assert _query(database,"SELECT is_base FROM bom_items WHERE parent_version_id=3")[0][0] is True
    before_downgrade = _snapshot(database)
    command.downgrade(config,'0008')
    assert _snapshot(database)==before_downgrade
    command.upgrade(config,'head')
    assert _snapshot(database)==before_downgrade
    command.check(config)
