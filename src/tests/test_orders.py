from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest

from src.tests.test_configuration import CONFIG32, CONFIG64, build_configuration_fixture
from src.tests.test_bom_tree import make_version


@pytest.fixture
def order_pc(app_client, admin_headers, root_category):
    fixture = build_configuration_fixture(app_client, admin_headers, root_category['id'])
    variants = []
    for name, configuration in [('32 ГБ', CONFIG32), ('64 ГБ', CONFIG64)]:
        response = app_client.post(
            f"/database/configuration-templates/{fixture['template']['id']}/variants",
            headers=admin_headers, json={'name': name, 'configuration': configuration},
        )
        assert response.status_code == 201, response.text
        variants.append(response.json())
    return fixture | {'variants': variants}


def create(client, headers, fixture, index=0, quantity='1'):
    response = client.post('/database/orders', headers=headers, json={
        'product_id': fixture['products']['pc']['id'], 'variant_id': fixture['variants'][index]['id'],
        'quantity': quantity,
    })
    assert response.status_code == 201, response.text
    return response.json()


def test_order_specifications_differ_and_scale_all_levels(app_client, admin_headers, order_pc):
    fixture = order_pc
    orders = [create(app_client, admin_headers, fixture), create(app_client, admin_headers, fixture, 1, '3')]
    views = []
    for index, order in enumerate(orders):
        assert order['created_at'] and order['product_name'] == fixture['products']['pc']['name']
        assert order['variant_name'] == fixture['variants'][index]['name']
        assert app_client.get(f"/database/orders/{order['id']}").json() == order
        response = app_client.get(f"/database/orders/{order['id']}/specification")
        assert response.status_code == 200, response.text
        view = response.json()
        assert view['order'] == order
        assert view['configuration'] == [CONFIG32, CONFIG64][index]
        expected = app_client.post(f"/database/configuration-variants/{order['variant_id']}/calculate",
                                  json={'production_quantity': order['quantity']}).json()
        assert view['calculation'] == expected
        assert Decimal(view['calculation']['total_cost']) == [1700, 5940][index]
        ram_id = fixture['products'][['ram16', 'ram32'][index]]['id']
        ram = next(row for row in view['tree'] if row['product']['id'] == ram_id)
        assert ram['level'] == 2 and Decimal(ram['calculated_quantity']) == [2, 6][index]
        assert Decimal(view['calculation']['services_cost']) == [0, 60][index]
        views.append(view)
    assert views[0]['tree'] != views[1]['tree']
    fractional = create(app_client, admin_headers, fixture, 0, '0.125')
    view = app_client.get(f"/database/orders/{fractional['id']}/specification").json()
    assert Decimal(view['calculation']['total_cost']) == Decimal('212.5')
    assert Decimal(next(row['quantity'] for row in view['calculation']['items'] if row['product']['id'] == fixture['products']['ram16']['id'])) == Decimal('0.25')


def test_order_is_frozen_after_catalogue_and_template_changes(app_client, admin_headers, order_pc):
    fixture = order_pc
    order = create(app_client, admin_headers, fixture, 1, '2')
    url = f"/database/orders/{order['id']}/specification"
    before = app_client.get(url).json()
    product = fixture['products']['pc']
    for key in ['pc', 'ram32']:
        original = fixture['products'][key]
        response = app_client.patch(f"/database/products/{original['id']}", headers=admin_headers,
                                    json={'name': 'Изменено '+key, 'price': '123456', 'quantity': 0})
        assert response.status_code == 200, response.text
    response = app_client.post(f"/database/product-versions/{fixture['versions']['pc']['id']}/configuration-templates",
                               headers=admin_headers, json=fixture['body'] | dict(name='Новый шаблон', rules=[]))
    assert response.status_code == 201, response.text
    make_version(app_client, admin_headers, product['id'])
    assert app_client.get(url).json() == before
    # Произвольная замена количества или варианта у заказа не предусмотрена API.
    assert app_client.patch(f"/database/orders/{order['id']}", headers=admin_headers, json={'quantity': '9'}).status_code == 405
    assert app_client.delete(f"/database/orders/{order['id']}", headers=admin_headers).status_code == 405


def test_order_roles_invalid_references_and_invalid_variant(app_client, admin_headers, user_headers, order_pc):
    fixture = order_pc
    payload = dict(product_id=fixture['products']['pc']['id'], variant_id=fixture['variants'][0]['id'], quantity='1')
    for headers, code in [({}, 401), (user_headers, 403)]:
        assert app_client.post('/database/orders', headers=headers, json=payload).status_code == code
    for changed, expected in [({'variant_id': 999999}, 404), ({'product_id': 999999}, 404),
                              ({'product_id': fixture['products']['ram16']['id']}, 400)]:
        assert app_client.post('/database/orders', headers=admin_headers, json=payload | changed).status_code == expected
    for changed in [{'quantity': '0'}, {'quantity': '-1'}, {'quantity': 'NaN'}, {'quantity': 'Infinity'},
                    {'quantity': '0.0000001'}, {'quantity': '1000000000000'}, {'snapshot': {}}, {'variant_id': None}]:
        response = app_client.post('/database/orders', headers=admin_headers, json=payload | changed)
        assert response.status_code == 422, response.text
    # Недопустимая конфигурация не может стать сохранённым вариантом и затем заказом.
    url = f"/database/configuration-templates/{fixture['template']['id']}/variants"
    assert app_client.post(url, headers=admin_headers, json={'name': 'Запрет', 'configuration': CONFIG64 | {'cooling': 'std'}}).status_code == 400
    assert app_client.get('/database/orders').json()['total'] == 0
    for path in ['/database/orders/999999', '/database/orders/999999/specification', '/database/orders?product_id=999999']:
        assert app_client.get(path).status_code == 404
    for suffix in ['?limit=0', '?limit=101', '?offset=-1', '?product_id=0']:
        assert app_client.get('/database/orders'+suffix).status_code == 422
    order = create(app_client, admin_headers, fixture)
    assert app_client.get(f"/database/orders/{order['id']}/specification", headers=user_headers).status_code == 200


def test_order_pagination_and_concurrent_creates(app_client, admin_headers, order_pc):
    fixture = order_pc
    with ThreadPoolExecutor(max_workers=2) as pool:
        orders = list(pool.map(lambda _: create(app_client, admin_headers, fixture), range(2)))
    assert len({order['id'] for order in orders}) == 2
    result = app_client.get('/database/orders', params={'limit': 1, 'offset': 0, 'product_id': fixture['products']['pc']['id']}).json()
    assert result['total'] == 2 and result['limit'] == 1 and result['offset'] == 0
    assert result['items'][0]['id'] == max(order['id'] for order in orders)
    second = app_client.get('/database/orders', params={'limit': 1, 'offset': 1}).json()
    assert second['items'][0]['id'] == min(order['id'] for order in orders)
    assert app_client.get('/database/orders?offset=99').json()['items'] == []
    assert app_client.get('/database/orders?product_id='+str(fixture['products']['ram16']['id'])).json()['total'] == 0



def test_order_decimal_boundaries_remain_exact(app_client, admin_headers, order_pc):
    for quantity in ['0.000001', '999999999999.999999']:
        order = create(app_client, admin_headers, order_pc, quantity=quantity)
        response = app_client.get(f"/database/orders/{order['id']}/specification")
        assert response.status_code == 200, response.text
        result = response.json()
        assert Decimal(result['calculation']['total_cost']) == Decimal(quantity)*Decimal('1700')
        ram = next(row for row in result['tree'] if row['product']['id'] == order_pc['products']['ram16']['id'])
        assert Decimal(ram['calculated_quantity']) == Decimal(quantity)*2
        assert app_client.get(f"/database/orders/{order['id']}/specification?quantity=99").json() == result
