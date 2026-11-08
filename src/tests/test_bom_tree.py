from decimal import Decimal

import pytest


def make_version(client, headers, product_id, items=None):
    response = client.post('/database/product-versions', headers=headers, json={
        'product_id': product_id, 'reason': 'Дерево состава', 'items': items or [],
    })
    assert response.status_code == 201, response.text
    return response.json()


def make_item(version, unit, quantity='1', for_quantity='1', position=0):
    return dict(component_version_id=version['id'], unit_id=unit['id'], quantity=quantity,
                for_quantity=for_quantity, position=position)


@pytest.fixture
def computer(api, app_client, admin_headers, root_category):
    pieces = api.create_unit('Штуки', 'шт')
    grams = api.create_unit('Граммы', 'г')
    hours = api.create_unit('Часы', 'ч')
    names_prices = [('Игровой компьютер', '999999'), ('Комплект охлаждения', '99999'),
                    ('Deepcool AK400', '3990'), ('Arctic MX-6', '495'), ('Работа специалиста', '2500')]
    products = [api.create_product(root_category['id'], name, price=price) for name, price in names_prices]
    cooler = make_version(app_client, admin_headers, products[2]['id'])
    paste = make_version(app_client, admin_headers, products[3]['id'])
    service = make_version(app_client, admin_headers, products[4]['id'])
    cooling = make_version(app_client, admin_headers, products[1]['id'], [
        make_item(cooler, pieces, position=10), make_item(paste, grams, quantity='2', position=20),
    ])
    pc = make_version(app_client, admin_headers, products[0]['id'], [
        make_item(cooling, pieces, position=20), make_item(service, hours, position=10),
    ])
    return products, pc, cooling, cooler, paste, service


def test_find_bom_nested_computer_costs_and_paths(app_client, computer):
    products, pc, cooling, cooler, paste, service = computer
    response = app_client.get(f"/database/products/{products[0]['id']}/bom")
    assert response.status_code == 200, response.text
    items = response.json()
    assert [row['product']['name'] for row in items] == [
        'Работа специалиста', 'Комплект охлаждения', 'Deepcool AK400', 'Arctic MX-6',
    ]
    assert [row['level'] for row in items] == [1, 1, 2, 2]
    assert all(row['root_version_id'] == pc['id'] for row in items)
    assembly, cooler_item, paste_item = items[1:]
    assert paste_item['path'][:-1] == assembly['path']
    assert paste_item['version_path'] == [pc['id'], cooling['id'], paste['id']]
    assert paste_item['product']['designation'] == f"PRD-{products[3]['id']}"
    assert paste_item['product']['id'] == products[3]['id']
    assert paste_item['unit']['short_name'] == 'г'
    assert Decimal(paste_item['quantity']) == 2 and Decimal(paste_item['for_quantity']) == 1
    assert Decimal(paste_item['calculated_quantity']) == 2
    assert Decimal(paste_item['unit_price']) == 495
    assert Decimal(paste_item['line_cost']) == 990
    assert Decimal(cooler_item['line_cost']) == 3990
    assert Decimal(assembly['unit_price']) == Decimal(assembly['line_cost']) == 4980
    assert assembly['is_leaf'] is False and paste_item['is_leaf'] is True
    assert sum(Decimal(row['line_cost']) for row in items if row['is_leaf']) == 7480
    assert all(isinstance(row[field], str) for row in items
               for field in ['quantity', 'for_quantity', 'calculated_quantity', 'unit_price', 'line_cost'])
    assert app_client.get(f"/database/products/{products[0]['id']}/bom").json() == items


def test_shared_leaf_appears_in_both_paths_and_denominator_is_applied(api, app_client, admin_headers, root_category):
    unit = api.create_unit('Штуки', 'шт')
    products = [api.create_product(root_category['id'], name, price='0.01') for name in ['A', 'B', 'C', 'X']]
    x = make_version(app_client, admin_headers, products[3]['id'])
    b = make_version(app_client, admin_headers, products[1]['id'], [make_item(x, unit, '5')])
    c = make_version(app_client, admin_headers, products[2]['id'], [make_item(x, unit, '70', '10')])
    a = make_version(app_client, admin_headers, products[0]['id'], [
        make_item(b, unit, '2', position=10), make_item(c, unit, '3', position=20),
    ])
    response = app_client.get(f"/database/products/{products[0]['id']}/bom?version_id={a['id']}")
    assert response.status_code == 200, response.text
    rows = response.json()
    assert [row['component_version_id'] for row in rows] == [b['id'], x['id'], c['id'], x['id']]
    leaves = [row for row in rows if row['is_leaf']]
    assert [Decimal(row['calculated_quantity']) for row in leaves] == [10, 21]
    assert leaves[0]['path'] != leaves[1]['path']
    assert leaves[0]['version_path'] != leaves[1]['version_path']
    assert sum(Decimal(row['line_cost']) for row in leaves) == Decimal('0.31')


def test_empty_product_and_explicit_version_selection(api, app_client, admin_headers, root_category):
    unit = api.create_unit('Штуки', 'шт')
    product = api.create_product(root_category['id'], 'Без состава')
    component = api.create_product(root_category['id'], 'Компонент')
    url = f"/database/products/{product['id']}/bom"
    assert app_client.get(url).json() == []
    first = make_version(app_client, admin_headers, product['id'])
    leaf = make_version(app_client, admin_headers, component['id'])
    second = make_version(app_client, admin_headers, product['id'], [make_item(leaf, unit)])
    assert app_client.get(url + f"?version_id={first['id']}").json() == []
    assert app_client.get(url).json()[0]['root_version_id'] == second['id']
    for bad_version in [999999, leaf['id']]:
        response = app_client.get(url + f'?version_id={bad_version}')
        assert response.status_code == 404, response.text
    assert app_client.get('/database/products/999999/bom').status_code == 404
    assert app_client.get(url + '?version_id=0').status_code == 422


def test_find_bom_has_no_fixed_depth_or_numeric_18_6_limit(api, app_client, admin_headers, root_category):
    unit = api.create_unit('Штуки', 'шт')
    product = api.create_product(root_category['id'], 'Точный компонент', price='0.01')
    version = make_version(app_client, admin_headers, product['id'])
    # На каждом уровне 0.1: на 12-м нужны 12 знаков, ограничение NumericValue здесь неверно.
    for index in range(12):
        product = api.create_product(root_category['id'], f'Сборка {index}')
        version = make_version(app_client, admin_headers, product['id'], [make_item(version, unit, '0.1')])
    response = app_client.get(f"/database/products/{product['id']}/bom")
    assert response.status_code == 200, response.text
    rows = response.json()
    assert len(rows) == 12 and rows[-1]['level'] == 12
    assert len(rows[-1]['path']) == 12 and len(rows[-1]['version_path']) == 13
    assert Decimal(rows[-1]['calculated_quantity']) == Decimal('0.000000000001')
    assert Decimal(rows[-1]['line_cost']) == Decimal('0.00000000000001')


def test_find_bom_calculated_amounts_can_exceed_source_column_limits(api, app_client, admin_headers, root_category):
    unit = api.create_unit('Штуки', 'шт')
    component = api.create_product(root_category['id'], 'Дорогой компонент', price='9999999999.99')
    assembly = api.create_product(root_category['id'], 'Крупная партия')
    leaf = make_version(app_client, admin_headers, component['id'])
    make_version(app_client, admin_headers, assembly['id'], [make_item(leaf, unit, '999999999999.999999')])
    response = app_client.get(f"/database/products/{assembly['id']}/bom")
    assert response.status_code == 200, response.text
    row = response.json()[0]
    assert Decimal(row['calculated_quantity']) == Decimal('999999999999.999999')
    assert Decimal(row['unit_price']) == Decimal('9999999999.99')
    assert Decimal(row['line_cost']) == Decimal('9999999999989999990000.00000001')


def test_tree_production_quantity_matches_calculation_and_keeps_local_norms(app_client, computer):
    products, pc, cooling, cooler, paste, service = computer
    url = f"/database/products/{products[0]['id']}/bom"
    response = app_client.get(url, params={'production_quantity':'3','version_id':pc['id']})
    assert response.status_code == 200, response.text
    rows = response.json()
    paste_row = next(row for row in rows if row['component_version_id'] == paste['id'])
    assert Decimal(paste_row['quantity']) == 2 and Decimal(paste_row['for_quantity']) == 1
    assert Decimal(paste_row['calculated_quantity']) == 6
    assert Decimal(paste_row['unit_price']) == 495 and Decimal(paste_row['line_cost']) == 2970
    calculation = app_client.post(f"/database/products/{products[0]['id']}/bom/calculate", json={
        'production_quantity':'3','version_id':pc['id'],
    }).json()
    assert sum(Decimal(row['line_cost']) for row in rows if row['is_leaf']) == Decimal(calculation['total_cost']) == 22440
    for quantity in ['0','-1','NaN','Infinity','0.0000001']:
        assert app_client.get(url,params={'production_quantity':quantity}).status_code == 422
