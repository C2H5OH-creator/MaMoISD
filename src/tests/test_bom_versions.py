from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest

from src.tests.test_bom_tree import make_item, make_version


def approve(client, headers, version):
    response = client.post(f"/database/product-versions/{version['id']}/approve",headers=headers,json={'reason':'Утверждение'})
    assert response.status_code == 200, response.text
    assert response.json()['status'] == 'approved' and response.json()['approved_at']
    return response.json()


@pytest.fixture
def version_catalog(api, app_client, admin_headers):
    category = api.create_category('Накопители')
    unit = api.create_unit('Штуки','шт')
    products = [api.create_product(category['id'],name,price=price) for name,price in [
        ('ПК','9999'),('Исходный SSD','100'),('Новый SSD','200'),
    ]]
    old = make_version(app_client,admin_headers,products[1]['id'])
    new = make_version(app_client,admin_headers,products[2]['id'])
    root = make_version(app_client,admin_headers,products[0]['id'],[make_item(old,unit,'2')])
    return products, old, new, root, unit, category


def test_approval_copy_replace_history_and_frozen_catalog(app_client, admin_headers, api, version_catalog):
    products, old, new, root, unit, category = version_catalog
    # Не утверждаем компоненты молча, не оставляем историю неудачного утверждения.
    history_url = f"/database/product-versions/{root['id']}/changes"
    history_before = app_client.get(history_url).json()
    response = app_client.post(f"/database/product-versions/{root['id']}/approve",headers=admin_headers,json={'reason':'Сборка'})
    assert response.status_code == 400 and 'компонентов' in response.json()['detail']
    assert app_client.get(history_url).json() == history_before
    approve(app_client,admin_headers,old)
    approve(app_client,admin_headers,new)
    approved = approve(app_client,admin_headers,root)
    tree_url = f"/database/products/{products[0]['id']}/bom?version_id={root['id']}"
    calc_url = f"/database/products/{products[0]['id']}/bom/calculate"
    first_tree = app_client.get(tree_url).json()
    first_calc = app_client.post(calc_url,json={'version_id':root['id']}).json()
    assert Decimal(first_calc['total_cost']) == 200
    # Меняем цену, имя, классификацию и единицу справочника, а утверждённый ответ остаётся тем же.
    other = api.create_category('Новый класс')
    response = app_client.patch(f"/database/products/{products[1]['id']}",headers=admin_headers,json=dict(
        name='Переименованный SSD',price='999',quantity=1,description=None,parameter_values=[],
    ))
    assert response.status_code == 200, response.text
    assert app_client.patch(f"/database/products/{products[1]['id']}/move",headers=admin_headers,json={'new_category_id':other['id']}).status_code == 200
    response = app_client.patch(f"/database/measurement-units/{unit['id']}",headers=admin_headers,json=dict(full_name='Единицы',short_name='ед',description=None))
    assert response.status_code == 200, response.text
    assert app_client.get(tree_url).json() == first_tree
    assert app_client.post(calc_url,json={'version_id':root['id']}).json() == first_calc
    filtered = app_client.post(calc_url,json={'version_id':root['id'],'category_id':category['id']}).json()
    assert Decimal(filtered['total_cost']) == 200
    response = app_client.post(f"/database/product-versions/{root['id']}/draft",headers=admin_headers,json={'reason':'Обновить SSD'})
    assert response.status_code == 201, response.text
    draft = response.json()
    assert draft['source_version_id'] == root['id'] and draft['base_version_id'] is None
    assert draft['version_number'] == 2 and draft['status'] == 'draft'
    items_url = f"/database/product-versions/{draft['id']}/items"
    item = app_client.get(items_url).json()[0]
    assert item['id'] != first_tree[0]['id'] and item['component_version_id'] == old['id']
    response = app_client.patch(f"/database/bom-items/{item['id']}",headers=admin_headers,json=dict(
        component_version_id=new['id'],quantity='2',for_quantity='1',unit_id=unit['id'],position=0,reason='Замена SSD',
    ))
    assert response.status_code == 200, response.text
    assert app_client.get(tree_url).json() == first_tree
    assert app_client.post(calc_url,json={'version_id':root['id']}).json() == first_calc
    assert Decimal(app_client.post(calc_url,json={'version_id':draft['id']}).json()['total_cost']) == 400
    changes = app_client.get(f"/database/products/{products[0]['id']}/changes").json()
    replacement = next(change for change in changes if change['operations'][0]['operation']=='replace')
    assert replacement['product_version_id'] == draft['id'] and replacement['version_number'] == 2
    assert replacement['created_at'] and replacement['reason'] == 'Замена SSD'
    assert replacement['operations'][0]['before']['component_version_id'] == old['id']
    assert replacement['operations'][0]['after']['component_version_id'] == new['id']
    response = app_client.post(f"/database/product-versions/{root['id']}/changes",headers=admin_headers,json={
        'description':' Проверено повторным расчётом ','reason':'Приёмка',
    })
    assert response.status_code == 201, response.text
    assert response.json()['description']=='Проверено повторным расчётом'
    assert response.json()['operations']==[{'operation':'note'}]
    assert app_client.get(f"/database/product-versions/{root['id']}").json() == approved
    # По умолчанию пока выбирается v1, затем после утверждения v2 — она.
    assert app_client.post(calc_url,json={}).json()['version_id'] == root['id']
    approve(app_client,admin_headers,draft)
    assert app_client.post(calc_url,json={}).json()['version_id'] == draft['id']
    assert app_client.post(calc_url,json={'version_id':root['id']}).json() == first_calc


def test_version_actions_roles_missing_and_validation(app_client, admin_headers, user_headers, version_catalog):
    products, old, new, root, unit, category = version_catalog
    for suffix, body in [('draft',{'reason':'Копия'}),('approve',{'reason':'Утверждение'}),('changes',{'description':'Заметка','reason':'Причина'})]:
        for headers, expected in [({},401),(user_headers,403)]:
            assert app_client.post(f"/database/product-versions/{root['id']}/{suffix}",headers=headers,json=body).status_code == expected
        assert app_client.post(f'/database/product-versions/999999/{suffix}',headers=admin_headers,json=body).status_code == 404
        assert app_client.post(f"/database/product-versions/{root['id']}/{suffix}",headers=admin_headers,json=body|{'reason':' '}).status_code == 422
    assert app_client.post(f"/database/product-versions/{root['id']}/draft",headers=admin_headers,json={'reason':'Нельзя'}).status_code == 400
    assert app_client.post(f"/database/product-versions/{root['id']}/changes",headers=admin_headers,json={'reason':'Попытка','description':'Заметка','operations':[{'operation':'add'}]}).status_code == 422
    assert app_client.get('/database/products/999999/changes').status_code == 404
    approve(app_client,admin_headers,old)
    approve(app_client,admin_headers,root)
    before = app_client.get(f"/database/product-versions/{root['id']}/changes").json()
    assert app_client.post(f"/database/product-versions/{root['id']}/approve",headers=admin_headers,json={'reason':'Повтор'}).status_code == 400
    assert app_client.get(f"/database/product-versions/{root['id']}/changes").json() == before
    item = app_client.get(f"/database/product-versions/{root['id']}/items").json()[0]
    assert app_client.request('DELETE',f"/database/bom-items/{item['id']}",headers=admin_headers,json={'reason':'Попытка'}).status_code == 400


def test_parallel_copy_numbers_and_approval_are_atomic(app_client, admin_headers, version_catalog):
    products, old, new, root, unit, category = version_catalog
    approve(app_client,admin_headers,old)
    approve(app_client,admin_headers,root)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: app_client.post(f"/database/product-versions/{root['id']}/draft",headers=admin_headers,json={'reason':'Копия'}),range(2)))
    assert all(response.status_code==201 for response in responses),[response.text for response in responses]
    assert sorted(response.json()['version_number'] for response in responses) == [2,3]
    draft = responses[0].json()
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: app_client.post(f"/database/product-versions/{draft['id']}/approve",headers=admin_headers,json={'reason':'Утверждение'}),range(2)))
    assert sorted(response.status_code for response in responses) == [200,400]
    history = app_client.get(f"/database/product-versions/{draft['id']}/changes").json()
    assert sum(operation['operation']=='approve' for change in history for operation in change['operations']) == 1


def test_approval_incompatible_units_rolls_back_snapshot_and_history(api, app_client, admin_headers):
    category = api.create_category('Класс')
    units = [api.create_unit('Штуки','шт'),api.create_unit('Граммы','г')]
    products = [api.create_product(category['id'],name) for name in ['A','B','C','X']]
    x = approve(app_client,admin_headers,make_version(app_client,admin_headers,products[3]['id']))
    b = approve(app_client,admin_headers,make_version(app_client,admin_headers,products[1]['id'],[make_item(x,units[0])]))
    c = approve(app_client,admin_headers,make_version(app_client,admin_headers,products[2]['id'],[make_item(x,units[1])]))
    a = make_version(app_client,admin_headers,products[0]['id'],[make_item(b,units[0]),make_item(c,units[0],position=1)])
    history_url = f"/database/product-versions/{a['id']}/changes"
    before = app_client.get(history_url).json()
    response = app_client.post(f"/database/product-versions/{a['id']}/approve",headers=admin_headers,json={'reason':'Проверка'})
    assert response.status_code == 400 and 'разные единицы' in response.json()['detail']
    assert app_client.get(history_url).json() == before
    assert app_client.get(f"/database/product-versions/{a['id']}").json()['status'] == 'draft'


def test_different_frozen_prices_are_not_merged_into_a_false_unit_price(api, app_client, admin_headers):
    category = api.create_category('Компоненты')
    unit = api.create_unit('Штуки','шт')
    product = api.create_product(category['id'],'X',price='1')
    first = approve(app_client,admin_headers,make_version(app_client,admin_headers,product['id']))
    response = app_client.patch(f"/database/products/{product['id']}",headers=admin_headers,json=dict(
        name='X новый',price='2',quantity=1,description=None,parameter_values=[],
    ))
    assert response.status_code == 200, response.text
    second = app_client.post(f"/database/product-versions/{first['id']}/draft",headers=admin_headers,json={'reason':'Новая цена'}).json()
    second = approve(app_client,admin_headers,second)
    branches = []
    for name, component in [('B',first),('C',second)]:
        branch_product = api.create_product(category['id'],name)
        branches.append(approve(app_client,admin_headers,make_version(app_client,admin_headers,branch_product['id'],[make_item(component,unit)])))
    root_product = api.create_product(category['id'],'A')
    root = approve(app_client,admin_headers,make_version(app_client,admin_headers,root_product['id'],[
        make_item(branches[0],unit),make_item(branches[1],unit,position=1),
    ]))
    response = app_client.post(f"/database/products/{root_product['id']}/bom/calculate",json={'version_id':root['id']})
    assert response.status_code == 200, response.text
    result = response.json()
    assert len(result['items']) == 2 and Decimal(result['total_cost']) == 3
    assert sorted(Decimal(row['unit_price']) for row in result['items']) == [1,2]
    assert sum(Decimal(row['quantity']) for row in result['items']) == 2
    assert {row['product']['name'] for row in result['items']} == {'X','X новый'}
