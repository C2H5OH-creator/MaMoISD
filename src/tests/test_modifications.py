from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest

from src.tests.test_bom_calculation import demo_pc
from src.tests.test_bom_tree import make_item, make_version
from src.tests.test_bom_versions import approve


@pytest.fixture
def approved_pc(demo_pc, app_client, admin_headers, api):
    products, versions, physical, services = demo_pc
    parameter = api.create_parameter('pc_label',name='Модель',parameter_type='string')
    api.assign_parameter(products['pc']['category_id'],parameter['id'])
    api.set_parameter_value(products['pc']['id'],parameter['id'],{'val_str':'Исходная модель'})
    for version in versions.values():
        approve(app_client,admin_headers,version)
    return products,versions,parameter


def test_modification_full_copy_and_independent_changes(app_client,admin_headers,api,approved_pc):
    products,versions,parameter = approved_pc
    base = versions['pc']
    base_tree_url = f"/database/products/{products['pc']['id']}/bom?version_id={base['id']}"
    base_calc_url = f"/database/products/{products['pc']['id']}/bom/calculate"
    base_tree = app_client.get(base_tree_url).json()
    base_calc = app_client.post(base_calc_url,json={'version_id':base['id']}).json()
    base_history = app_client.get(f"/database/product-versions/{base['id']}/changes").json()
    response = app_client.post(f"/database/product-versions/{base['id']}/modifications",headers=admin_headers,json={
        'name':' Игровой компьютер с 64 ГБ RAM ','reason':'Увеличение памяти',
    })
    assert response.status_code == 201,response.text
    product,version = response.json()['product'],response.json()['version']
    assert product['name']=='Игровой компьютер с 64 ГБ RAM'
    assert product['id'] != products['pc']['id'] and product['quantity']==0 and product['status']=='draft'
    assert version['base_version_id']==base['id'] and version['source_version_id'] is None
    assert version['product_id']==product['id'] and version['version_number']==1
    assert product['parameter_values'][0]['val_str']=='Исходная модель'
    api.set_parameter_value(product['id'],parameter['id'],{'val_str':'Модификация 64 ГБ'})
    assert app_client.get(f"/database/products/{products['pc']['id']}").json()['parameter_values'][0]['val_str']=='Исходная модель'
    prefix = f"/database/product-versions/{version['id']}"
    items = app_client.get(prefix+'/items').json()
    original = app_client.get(f"/database/product-versions/{base['id']}/items").json()
    assert len(items)==len(original) and all(row['is_base'] for row in items)
    fields = ['component_version_id','quantity','for_quantity','unit_id','position']
    assert [{key:row[key] for key in fields} for row in items] == [{key:row[key] for key in fields} for row in original]
    assert not {row['id'] for row in items} & {row['id'] for row in original}
    calc_url = f"/database/products/{product['id']}/bom/calculate"
    result = app_client.post(calc_url,json={}).json()
    assert Decimal(result['total_cost'])==149610
    assert len(result['items'])==len(base_calc['items'])
    # Унаследованную позицию можно заменить; происхождение сохраняет сервер даже при default false.
    ram = api.create_product(products['ram']['category_id'],'Комплект памяти 64 ГБ',price='21990')
    ram_version = approve(app_client,admin_headers,make_version(app_client,admin_headers,ram['id']))
    copied_ram = next(row for row in items if row['component_version_id']==versions['ram']['id'])
    response = app_client.patch(f"/database/bom-items/{copied_ram['id']}",headers=admin_headers,json=dict(
        component_version_id=ram_version['id'],quantity='1',for_quantity='1',unit_id=copied_ram['unit_id'],
        position=copied_ram['position'],reason='Замена памяти',
    ))
    assert response.status_code==200,response.text
    assert response.json()['is_base'] is True
    assert Decimal(app_client.post(calc_url,json={}).json()['total_cost'])==160610
    packaging = next(row for row in items if row['component_version_id']==versions['packaging']['id'])
    response = app_client.request('DELETE',f"/database/bom-items/{packaging['id']}",headers=admin_headers,json={'reason':'Без упаковки'})
    assert response.status_code==200,response.text
    result = app_client.post(calc_url,json={}).json()
    assert Decimal(result['total_cost'])==160160
    assert products['box']['id'] not in {row['product']['id'] for row in result['items']}
    extra = api.create_product(products['ram']['category_id'],'Дополнительный переходник',price='100')
    extra_version = approve(app_client,admin_headers,make_version(app_client,admin_headers,extra['id']))
    response = app_client.post('/database/bom-items',headers=admin_headers,json=dict(
        parent_version_id=version['id'],component_version_id=extra_version['id'],quantity='1',unit_id=copied_ram['unit_id'],
        position=100,reason='Дополнение комплекта',
    ))
    assert response.status_code==201,response.text
    assert response.json()['is_base'] is False
    assert Decimal(app_client.post(calc_url,json={}).json()['total_cost'])==160260
    assert app_client.get(base_tree_url).json()==base_tree
    assert app_client.post(base_calc_url,json={'version_id':base['id']}).json()==base_calc
    assert app_client.get(f"/database/product-versions/{base['id']}/changes").json()==base_history
    changes = app_client.get(prefix+'/changes').json()
    assert changes[0]['operations'][0]=={'operation':'modification','base_version_id':base['id']}
    # Копирование уже изменённой модификации сохраняет флаги и ссылку на первоначальную базу.
    approve(app_client,admin_headers,version)
    nested = app_client.post(prefix+'/modifications',headers=admin_headers,json={
        'name':'Модификация второго уровня','reason':'Новая комплектация на основе модификации',
    })
    assert nested.status_code==201,nested.text
    nested_product,nested_version = nested.json()['product'],nested.json()['version']
    assert nested_version['base_version_id']==version['id']
    assert all(row['is_base'] for row in app_client.get(f"/database/product-versions/{nested_version['id']}/items").json())
    assert Decimal(app_client.post(f"/database/products/{nested_product['id']}/bom/calculate",json={}).json()['total_cost'])==160260
    response = app_client.post(prefix+'/draft',headers=admin_headers,json={'reason':'Следующая версия модификации'})
    assert response.status_code==201,response.text
    next_version = response.json()
    assert next_version['base_version_id']==base['id'] and next_version['source_version_id']==version['id']
    next_items = app_client.get(f"/database/product-versions/{next_version['id']}/items").json()
    assert any(row['component_version_id']==ram_version['id'] and row['is_base'] for row in next_items)
    assert any(row['component_version_id']==extra_version['id'] and not row['is_base'] for row in next_items)
    empty = app_client.post('/database/product-versions',headers=admin_headers,json={'product_id':product['id'],'reason':'Пустая спецификация'})
    assert empty.status_code==201 and empty.json()['base_version_id']==base['id'],empty.text
    # Новая версия самого базового изделия не меняет связь или состав модификации.
    new_base = app_client.post(f"/database/product-versions/{base['id']}/draft",headers=admin_headers,json={'reason':'Новая база'})
    assert new_base.status_code==201,new_base.text
    assert Decimal(app_client.post(calc_url,json={'version_id':version['id']}).json()['total_cost'])==160260


def test_modification_validation_roles_and_duplicate_race(api,app_client,admin_headers,user_headers):
    category = api.create_category('Сборки')
    product = api.create_product(category['id'],'База')
    base = make_version(app_client,admin_headers,product['id'])
    url = f"/database/product-versions/{base['id']}/modifications"
    body = {'name':'Модификация','reason':'Новая комплектация'}
    for headers,expected in [({},401),(user_headers,403)]:
        assert app_client.post(url,headers=headers,json=body).status_code==expected
    assert app_client.post(url,headers=admin_headers,json=body).status_code==400
    for invalid in [{'name':' '},{'reason':' '},{'name':'x'*256},{'category_id':category['id']}]:
        assert app_client.post(url,headers=admin_headers,json=body|invalid).status_code==422
    assert app_client.post('/database/product-versions/999999/modifications',headers=admin_headers,json=body).status_code==404
    approve(app_client,admin_headers,base)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses=list(pool.map(lambda _:app_client.post(url,headers=admin_headers,json=body),range(2)))
    assert sorted(response.status_code for response in responses)==[201,400]
    modification=next(response.json() for response in responses if response.status_code==201)
    assert app_client.get(f"/database/products/{modification['product']['id']}/bom").json()==[]
    assert app_client.get(f"/database/product-versions/{base['id']}").json()['status']=='approved'
