"""Услуги маршрута дополняют FIND_BOM/CALC_BOM на лету (в версию не пишутся)."""
from decimal import Decimal

import pytest

from src.tests.test_bom_tree import make_item, make_version


@pytest.fixture
def world(api, app_client, admin_headers, root_category):
    units = {
        'piece': api.create_unit('Штуки', 'шт'),
        'service': api.create_unit('Услуги', 'усл'),
    }
    goods = api.create_category('Комплектующие')
    work = api.create_category('Работы и услуги')
    component = api.create_product(goods['id'], 'Комплектующее изделие', price='100.00')
    component_version = make_version(app_client, admin_headers, component['id'])
    response = app_client.post('/database/products', headers=admin_headers, json=dict(
        name='Тестирование', price='2000.00', quantity=1, description=None,
        category_id=work['id'], product_kind='service',
    ))
    assert response.status_code == 201, response.text
    service = response.json()
    service_version = make_version(app_client, admin_headers, service['id'])
    product = api.create_product(root_category['id'], 'Изделие с маршрутом', price='999999')
    version = make_version(app_client, admin_headers, product['id'], [
        make_item(component_version, units['piece'], '2', position=0),
    ])
    department = app_client.post('/database/departments', headers=admin_headers,
                                 json={'code': 'PROD', 'name': 'Производство'})
    assert department.status_code == 201, department.text
    grc = app_client.post('/database/grcs', headers=admin_headers, json={
        'code': 'ASSY', 'name': 'Сборочный участок', 'department_id': department.json()['id'],
    })
    assert grc.status_code == 201, grc.text
    profession = app_client.post('/database/professions', headers=admin_headers,
                                 json={'code': 'ASM', 'name': 'Сборщик'})
    assert profession.status_code == 201, profession.text
    klass = app_client.post('/database/operation-classes', headers=admin_headers,
                            json={'code': 'ASM', 'name': 'Сборка'})
    assert klass.status_code == 201, klass.text
    enumeration = api.create_enumeration('Квалификации')
    qualification = api.create_enumeration_value(enumeration['id'], value='Специалист', priority=1)
    return {
        'app_client': app_client, 'admin_headers': admin_headers, 'units': units,
        'product': product, 'version': version, 'component': component,
        'service': service, 'service_version': service_version,
        'operation_payload': {
            'kind': 'production', 'position': 10, 'name': 'Тестирование',
            'operation_class_id': klass.json()['id'], 'grc_id': grc.json()['id'],
            'profession_id': profession.json()['id'], 'qualification_id': qualification['id'],
            'setup_time': '10', 'piece_time': '30',
        },
    }


def create_operation(world, service_product_id):
    response = world['app_client'].post(
        f"/database/products/{world['product']['id']}/operations",
        headers=world['admin_headers'],
        json={**world['operation_payload'], 'service_product_id': service_product_id},
    )
    assert response.status_code == 201, response.text
    return response.json()


def calculate(world, **payload):
    response = world['app_client'].post(
        f"/database/products/{world['product']['id']}/bom/calculate", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def test_route_service_appears_in_tree_norms_and_works(world):
    client, product_id = world['app_client'], world['product']['id']
    service_id = world['service']['id']
    tree = client.get(f'/database/products/{product_id}/bom').json()
    assert all(row['product']['id'] != service_id for row in tree)

    operation = create_operation(world, service_id)
    tree = client.get(f'/database/products/{product_id}/bom').json()
    rows = [row for row in tree if row['product']['id'] == service_id]
    assert len(rows) == 1
    assert rows[0]['from_route'] is True
    assert rows[0]['product']['product_kind'] == 'service'
    assert rows[0]['is_leaf'] is True
    assert Decimal(rows[0]['calculated_quantity']) == 1

    result = calculate(world)
    assert Decimal(result['services_cost']) == Decimal('2000')
    assert Decimal(result['components_cost']) == Decimal('200')
    assert Decimal(result['total_cost']) == Decimal('2200')
    result = calculate(world, production_quantity='3')
    assert Decimal(result['services_cost']) == Decimal('6000')
    assert Decimal(result['total_cost']) == Decimal('6600')

    response = client.delete(f"/database/route-operations/{operation['id']}",
                             headers=world['admin_headers'])
    assert response.status_code == 200, response.text
    result = calculate(world)
    assert Decimal(result['services_cost']) == 0
    tree = client.get(f'/database/products/{product_id}/bom').json()
    assert all(row['product']['id'] != service_id for row in tree)


def test_route_service_deduped_against_version_items(world):
    client, headers = world['app_client'], world['admin_headers']
    response = client.post('/database/bom-items', headers=headers, json={
        'parent_version_id': world['version']['id'],
        'component_version_id': world['service_version']['id'],
        'unit_id': world['units']['service']['id'],
        'quantity': '1', 'for_quantity': '1', 'position': 5,
        'reason': 'Услуга в составе изделия',
    })
    assert response.status_code == 201, response.text
    create_operation(world, world['service']['id'])

    tree = client.get(f"/database/products/{world['product']['id']}/bom").json()
    rows = [row for row in tree if row['product']['id'] == world['service']['id']]
    assert len(rows) == 1
    assert rows[0]['from_route'] is False

    result = calculate(world)
    assert Decimal(result['services_cost']) == Decimal('2000')
    assert Decimal(result['total_cost']) == Decimal('2200')


def test_technology_tree_ignores_route_services(world):
    create_operation(world, world['service']['id'])
    response = world['app_client'].get(f"/database/products/{world['product']['id']}/technology/route")
    assert response.status_code == 200, response.text
    node_product_ids = {node['product']['id'] for node in response.json()['nodes']}
    assert world['service']['id'] not in node_product_ids
    assert world['product']['id'] in node_product_ids
