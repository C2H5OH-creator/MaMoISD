from decimal import Decimal

import pytest

from src.tests.test_bom_tree import make_item, make_version


@pytest.fixture
def demo_pc(api, app_client, admin_headers, root_category):
    units = {key: api.create_unit(name, short) for key, name, short in [
        ('piece', 'Штуки', 'шт'), ('gram', 'Граммы', 'г'), ('hour', 'Часы', 'ч'), ('service', 'Услуги', 'усл'),
    ]}
    physical = api.create_category('Комплектующие')
    goods = api.create_category('Детали и материалы', physical['id'])
    services = api.create_category('Работы')
    versions, products = {}, {}
    leaves = [
        ('board', 'Материнская плата ASUS ROG STRIX B650E-F', '24990', 'piece'),
        ('cpu', 'AMD Ryzen 5 7600', '22990', 'piece'),
        ('ram', 'Kingston FURY Beast DDR5 32 ГБ (комплект 2 модуля)', '10990', 'piece'),
        ('ssd', 'Samsung 990 PRO 1 ТБ', '11990', 'piece'),
        ('gpu', 'NVIDIA GeForce RTX 4060', '36990', 'piece'),
        ('psu', 'Corsair RM750e', '9990', 'piece'),
        ('case', 'Fractal Design North', '14990', 'piece'),
        ('cooler', 'Deepcool AK400', '3990', 'piece'), ('paste', 'Arctic MX-6', '495', 'gram'),
        ('sata', 'Кабель данных SATA III', '690', 'piece'),
        ('power', 'Кабель питания SATA', '590', 'piece'), ('pcie', 'Кабель PCIe 8-pin', '1190', 'piece'),
        ('screws', 'Винты M3 и 6-32', '50', 'piece'), ('standoffs', 'Стойки материнской платы', '90', 'piece'),
        ('fans', 'Arctic P12', '790', 'piece'),
        ('work', 'Сборка специалистом', '2500', 'hour'), ('setup', 'Настройка и тестирование', '1500', 'service'),
        ('box', 'Транспортировочная коробка', '300', 'piece'), ('bag', 'Антистатическая упаковка', '150', 'piece'),
    ]
    for key, name, price, unit_key in leaves:
        kind = 'service' if key in {'work', 'setup'} else 'component'
        category = services if kind == 'service' else goods
        response = app_client.post('/database/products', headers=admin_headers, json=dict(
            name=name, price=price, quantity=1, description=None, category_id=category['id'], product_kind=kind,
        ))
        assert response.status_code == 201, response.text
        products[key] = response.json()
        versions[key] = make_version(app_client, admin_headers, products[key]['id'])
    for key, name, children in [
        ('cooling', 'Комплект охлаждения', [('cooler', '1'), ('paste', '2')]),
        ('cables', 'Кабельный комплект', [('sata', '2'), ('power', '1'), ('pcie', '1')]),
        ('fasteners', 'Крепёжный комплект', [('screws', '20'), ('standoffs', '8')]),
        ('packaging', 'Упаковочный комплект', [('box', '1'), ('bag', '1')]),
    ]:
        # Заведомо высокая цена узла не должна повторно входить в расчёт.
        products[key] = api.create_product(root_category['id'], name, price='999999')
        items = [make_item(versions[child], units['gram' if child == 'paste' else 'piece'], quantity, position=i)
                 for i, (child, quantity) in enumerate(children)]
        versions[key] = make_version(app_client, admin_headers, products[key]['id'], items)
    products['pc'] = api.create_product(root_category['id'], 'Игровой компьютер', price='999999')
    top = ['board', 'cpu', 'ram', 'ssd', 'gpu', 'psu', 'case', 'cooling', 'cables', 'fasteners', 'fans', 'work', 'setup', 'packaging']
    items = [make_item(versions[key], units['hour' if key == 'work' else 'service' if key == 'setup' else 'piece'],
                       '3' if key == 'fans' else '1', position=i) for i, key in enumerate(top)]
    versions['pc'] = make_version(app_client, admin_headers, products['pc']['id'], items)
    return products, versions, physical, services


def calculate(client, product_id, **payload):
    response = client.post(f'/database/products/{product_id}/bom/calculate', json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def test_demonstration_pc_cost_and_quantities(app_client, demo_pc):
    products, versions, physical, services = demo_pc
    result = calculate(app_client, products['pc']['id'])
    assert result['version_id'] == versions['pc']['id']
    assert Decimal(result['total_cost']) == Decimal('149610')
    assert Decimal(result['services_cost']) == 4000
    assert Decimal(result['components_cost']) == 145610
    result = calculate(app_client, products['pc']['id'], production_quantity='3')
    assert Decimal(result['total_cost']) == 448830
    assert Decimal(result['services_cost']) == 12000
    assert Decimal(result['components_cost']) == 436830
    items = {row['product']['id']: row for row in result['items']}
    assert len(items) == 19
    for key, quantity in [('ram',3), ('sata',6), ('screws',60), ('paste',6), ('work',3), ('setup',3)]:
        assert Decimal(items[products[key]['id']]['quantity']) == quantity
    assert items[products['paste']['id']]['unit']['short_name'] == 'г'
    assert items[products['work']['id']]['unit']['short_name'] == 'ч'
    assert items[products['work']['id']]['is_stock_item'] is False
    assert items[products['sata']['id']]['is_stock_item'] is True
    assert all(products[key]['id'] not in items for key in ['cooling', 'cables', 'fasteners', 'packaging'])
    assert all(isinstance(row[field], str) for row in items.values() for field in ['quantity', 'unit_price', 'line_cost'])
    # Родительская категория включает товары дочерней, промежуточные узлы не включаются.
    filtered = calculate(app_client, products['pc']['id'], production_quantity='3', category_id=physical['id'])
    assert len(filtered['items']) == 17 and Decimal(filtered['total_cost']) == 436830
    assert Decimal(filtered['services_cost']) == 0
    service_result = calculate(app_client, products['pc']['id'], category_id=services['id'])
    assert len(service_result['items']) == 2 and Decimal(service_result['total_cost']) == 4000


def test_repeated_paths_denominator_and_different_leaf_versions(api, app_client, admin_headers, root_category):
    unit = api.create_unit('Штуки', 'шт')
    products = [api.create_product(root_category['id'], name, price='0.01') for name in ['A', 'B', 'C', 'X']]
    x1 = make_version(app_client, admin_headers, products[3]['id'])
    x2 = make_version(app_client, admin_headers, products[3]['id'])
    b = make_version(app_client, admin_headers, products[1]['id'], [make_item(x1,unit,'5')])
    c = make_version(app_client, admin_headers, products[2]['id'], [make_item(x2,unit,'70','10')])
    a = make_version(app_client, admin_headers, products[0]['id'], [make_item(b,unit,'2'),make_item(c,unit,'3',position=1)])
    for production, quantity, price in [('1','31','0.31'),('2','62','0.62'),('0.1','3.1','0.031')]:
        result = calculate(app_client, products[0]['id'], production_quantity=production, version_id=a['id'])
        assert len(result['items']) == 1
        row = result['items'][0]
        assert row['component_version_ids'] == [x1['id'],x2['id']]
        assert Decimal(row['quantity']) == Decimal(quantity)
        assert Decimal(result['total_cost']) == Decimal(price)
    new = make_version(app_client, admin_headers, products[0]['id'], [make_item(x1,unit,'20','10')])
    assert Decimal(calculate(app_client,products[0]['id'],version_id=new['id'])['items'][0]['quantity']) == 2


def test_incompatible_units_are_rejected_without_changes(api, app_client, admin_headers, root_category):
    pieces, grams = api.create_unit('Штуки','шт'), api.create_unit('Граммы','г')
    products = [api.create_product(root_category['id'], name) for name in ['A','B','C','X']]
    x = make_version(app_client, admin_headers, products[3]['id'])
    b = make_version(app_client, admin_headers, products[1]['id'], [make_item(x,pieces)])
    c = make_version(app_client, admin_headers, products[2]['id'], [make_item(x,grams)])
    a = make_version(app_client, admin_headers, products[0]['id'], [make_item(b,pieces),make_item(c,pieces,position=1)])
    prefix = f"/database/product-versions/{a['id']}"
    before = app_client.get(prefix+'/items').json(), app_client.get(prefix+'/changes').json()
    response = app_client.post(f"/database/products/{products[0]['id']}/bom/calculate",json={})
    assert response.status_code == 400, response.text
    assert 'разные единицы измерения' in response.json()['detail']
    assert (app_client.get(prefix+'/items').json(),app_client.get(prefix+'/changes').json()) == before
    unrelated = api.create_category('Отдельный класс')
    assert calculate(app_client,products[0]['id'],category_id=unrelated['id'])['items'] == []


def test_calculation_empty_missing_validation_and_public_post(api, app_client, admin_headers, user_headers, root_category):
    product = api.create_product(root_category['id'],'Без состава')
    url = f"/database/products/{product['id']}/bom/calculate"
    result = calculate(app_client,product['id'])
    assert result['items'] == [] and result['version_id'] is None and Decimal(result['total_cost']) == 0
    empty = make_version(app_client,admin_headers,product['id'])
    assert calculate(app_client,product['id'])['version_id'] == empty['id']
    assert app_client.post(url,json={},headers=user_headers).status_code == 200
    for payload in [{'production_quantity':'0'},{'production_quantity':'-1'}, {'production_quantity':'NaN'},
                    {'production_quantity':'Infinity'}, {'version_id':0}, {'category_id':-1}, {'extra':1}]:
        assert app_client.post(url,json=payload).status_code == 422
    for payload in [{'version_id':999999},{'category_id':999999}]:
        assert app_client.post(url,json=payload).status_code == 404
    assert app_client.post('/database/products/999999/bom/calculate',json={}).status_code == 404
    other = api.create_product(root_category['id'],'Другой товар')
    version = make_version(app_client,admin_headers,other['id'])
    assert app_client.post(url,json={'version_id':version['id']}).status_code == 404
    unit = api.create_unit('Штуки','шт')
    response = app_client.post('/database/bom-items',headers=admin_headers,json={
        'parent_version_id':empty['id'],'component_version_id':version['id'],'quantity':'1',
        'for_quantity':'0','unit_id':unit['id'],'reason':'Неверный знаменатель',
    })
    assert response.status_code == 422
    assert calculate(app_client,product['id'])['items'] == []


def test_calculation_preserves_large_decimal_results(api, app_client, admin_headers, root_category):
    unit = api.create_unit('Штуки','шт')
    x = api.create_product(root_category['id'],'Дорогой компонент',price='9999999999.99')
    a = api.create_product(root_category['id'],'Большая сборка')
    leaf = make_version(app_client,admin_headers,x['id'])
    make_version(app_client,admin_headers,a['id'],[make_item(leaf,unit,'999999999999.999999')])
    result = calculate(app_client,a['id'],production_quantity='3')
    assert Decimal(result['items'][0]['quantity']) == Decimal('2999999999999.999997')
    assert Decimal(result['total_cost']) == Decimal('29999999999969999970000.00000003')


def test_fractional_norm_divides_after_production_and_nested_factors(api, app_client, admin_headers, root_category):
    unit = api.create_unit('Штуки', 'шт')
    leaf, middle, root = [api.create_product(root_category['id'], name, price='9')
                          for name in ['Материал', 'Узел', 'Изделие']]
    leaf_version = make_version(app_client, admin_headers, leaf['id'])
    middle_version = make_version(app_client, admin_headers, middle['id'],
                                  [make_item(leaf_version, unit, '1', '3')])
    root_version = make_version(app_client, admin_headers, root['id'],
                                [make_item(middle_version, unit, '1')])
    result = calculate(app_client, root['id'], version_id=root_version['id'], production_quantity='3')
    assert Decimal(result['items'][0]['quantity']) == 1
    assert Decimal(result['total_cost']) == 9
    tree = app_client.get(f"/database/products/{root['id']}/bom", params={
        'version_id': root_version['id'], 'production_quantity': '3',
    }).json()
    assert Decimal(tree[-1]['calculated_quantity']) == 1
