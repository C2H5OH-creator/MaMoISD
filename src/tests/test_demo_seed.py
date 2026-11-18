"""Приёмка настоящего HTTP-seed на PostgreSQL, включая повтор и прерванный запуск."""
from decimal import Decimal

import pytest

from src.demo_seed import (
    ApiClient,
    BOM_PRODUCTS,
    CATEGORIES,
    CONFIGURATION_VARIANTS,
    DemoSeeder,
    QUALIFICATION_ENUM_NAME,
    SeedError,
    TECHNOLOGY_GRCS,
    TECHNOLOGY_OPERATION_CLASSES,
    TECHNOLOGY_PROFESSIONS,
    TECHNOLOGY_RATES,
    TOOLS_PRODUCTS,
)
from src.tests.conftest import TEST_DATABASE
from src.tests.db_support import _snapshot


class SeedClient:
    def __init__(self, client, headers):
        self.client = client
        self.headers = headers
        self.interrupt_variant = False

    def request(self, method, path, payload=None):
        if self.interrupt_variant and method == 'POST' and path.endswith('/variants'):
            self.interrupt_variant = False
            raise SeedError('Имитированное прерывание до сохранения варианта')
        response = self.client.request(method, path, headers=self.headers, json=payload)
        if response.status_code >= 400:
            raise SeedError(f'{method} {path}: {response.status_code}: {response.text}')
        return response.json() if response.content else None


def test_demo_seed_totals_contents_orders_and_no_writes_on_repeat(app_client, admin_headers):
    client = SeedClient(app_client, admin_headers)
    seed = DemoSeeder(client)
    seed.run()
    pc = seed._product_by('ASM', 'Игровой компьютер')
    result = client.request('POST', f"/database/products/{pc['id']}/bom/calculate", {})
    assert Decimal(result['total_cost']) == 149610
    assert Decimal(result['components_cost']) == 145610 and Decimal(result['services_cost']) == 4000
    assert {row['unit']['short_name'] for row in result['items']} == {'шт', 'г', 'ч', 'усл'}
    assert len(result['items']) == 19
    for key, qty in [('sata', 2), ('sata_power', 1), ('pcie_power', 1), ('screws', 20), ('paste', 2), ('fans', 3)]:
        product = seed._product_by(*BOM_PRODUCTS[key])
        assert next(Decimal(row['quantity']) for row in result['items'] if row['product']['id'] == product['id']) == qty
    server = client.request('POST', f"/database/products/{seed.versions['server']['product_id']}/bom/calculate", {})
    assert Decimal(server['total_cost']) > 0 and len(server['items']) > 14
    modified = client.request('POST', f"/database/products/{seed.versions['modification']['product_id']}/bom/calculate", {})
    assert Decimal(modified['total_cost']) == 160610
    orders = client.request('GET', '/database/orders')['items']
    assert len(orders) == 2
    for order in orders:
        view = client.request('GET', f"/database/orders/{order['id']}/specification")
        ram = [row for row in view['tree'] if 'один модуль' in row['product']['name']]
        assert len(ram) == 1 and ram[0]['level'] == 2
        assert Decimal(ram[0]['calculated_quantity']) == 2*Decimal(order['quantity'])
        expected = CONFIGURATION_VARIANTS[0 if view['configuration']['ram_gb'] == '32' else 1][2]
        assert Decimal(view['calculation']['total_cost']) == expected*Decimal(order['quantity'])
    assert seed.created['products'] == sum(len(category['products']) for category in CATEGORIES)
    tech_costing = client.request('POST', f"/database/products/{pc['id']}/technology/costing", {})
    assert Decimal(tech_costing['total_cost']) == 149610
    assert Decimal(tech_costing['materials']['total_cost']) == 145610
    assert Decimal(tech_costing['labor']['total_cost']) == 4000
    labor = client.request('POST', f"/database/products/{pc['id']}/technology/labor", {})
    assert Decimal(labor['total_minutes']) == 614
    route = client.request('GET', f"/database/products/{pc['id']}/technology/route")
    routed = [node for node in route['nodes'] if node['has_route']]
    assert route['nodes'][0]['has_route'] and len(routed) >= 5
    triple_costing = client.request('POST', f"/database/products/{pc['id']}/technology/costing", {'production_quantity': '3'})
    assert Decimal(triple_costing['materials']['total_cost']) == 436830
    assert Decimal(triple_costing['labor']['total_cost']) == 9920
    assert Decimal(triple_costing['total_cost']) == 446750
    before = _snapshot(TEST_DATABASE)
    repeat = DemoSeeder(client)
    repeat.run()
    assert not repeat.created
    assert _snapshot(TEST_DATABASE) == before
    # Правки карточки и новые черновики пользователя не перезаписываются seed.
    response = app_client.patch(f"/database/products/{pc['id']}", headers=admin_headers,
                                json={'name': pc['name'], 'price': '123', 'quantity': 7, 'description': 'Сохранить правки'})
    assert response.status_code == 200, response.text
    for key in ['pc', 'modification']:
        response = app_client.post(f"/database/product-versions/{seed.versions[key]['id']}/draft", headers=admin_headers,
                                   json={'reason': 'Сохранить пользовательский черновик'})
        assert response.status_code == 201, response.text
    before = _snapshot(TEST_DATABASE)
    repeat = DemoSeeder(client)
    repeat.run()
    assert not repeat.created and _snapshot(TEST_DATABASE) == before


def test_demo_seed_technology_dictionaries_routes_and_typical_process(app_client, admin_headers):
    client = SeedClient(app_client, admin_headers)
    seed = DemoSeeder(client)
    seed.run()
    departments = client.request('GET', '/database/departments')
    assert [item['code'] for item in departments] == ['PROD']
    grcs = client.request('GET', '/database/grcs')
    assert {item['code'] for item in grcs} == {code for code, _ in TECHNOLOGY_GRCS}
    professions = client.request('GET', '/database/professions')
    assert {item['code'] for item in professions} == {code for code, _ in TECHNOLOGY_PROFESSIONS}
    classes = client.request('GET', '/database/operation-classes')
    assert {item['code'] for item in classes} == {code for code, _ in TECHNOLOGY_OPERATION_CLASSES}
    rates = client.request('GET', '/database/profession-rates')
    assert len(rates) == len(TECHNOLOGY_RATES)
    enumerations = client.request('GET', '/database/enumerations')
    qualification_enum = next(item for item in enumerations if item['name'] == QUALIFICATION_ENUM_NAME)
    values = client.request('GET', f"/database/enumerations/{qualification_enum['id']}/values")
    assert {item['value'] for item in values if item['item_type'] == 'value'} == {'Стажёр', 'Специалист', 'Старший'}

    pc = seed._product_by('ASM', 'Игровой компьютер')
    operations = client.request('GET', f"/database/products/{pc['id']}/operations")
    assert len(operations) == 14
    production = [operation for operation in operations if operation['kind'] == 'production']
    assert len(production) == 6
    assembly = next(operation for operation in production if operation['position'] == 20)
    assert assembly['service_product_name'] == 'Сборка и кабель-менеджмент специалистом'
    resources = client.request('GET', f"/database/route-operations/{assembly['id']}/resources")
    assert any(resource['product_name'] == 'Отвёртка Phillips' for resource in resources)
    inputs = client.request('GET', f"/database/route-operations/{assembly['id']}/inputs")
    assert any(row['in_position'] == 10 for row in inputs)

    tools_category = next(item for item in client.request('GET', '/database/categories') if item['code'] == 'TOOLS')
    products_page = client.request('POST', '/database/products/search', {
        'filters': [], 'limit': 100, 'offset': 0, 'category_id': tools_category['id'], 'sort': 'default',
    })
    assert products_page['total'] == len(TOOLS_PRODUCTS)

    demo = seed._product_by('ASM', 'Стендовый прогон типовой')
    demo_state = client.request('GET', f"/database/products/{demo['id']}")
    assert demo_state['typical_process_id']
    demo_costing = client.request('POST', f"/database/products/{demo['id']}/technology/costing", {})
    assert Decimal(demo_costing['materials']['total_cost']) == Decimal('3465.00')
    assert Decimal(demo_costing['labor']['total_cost']) == Decimal('2550.00')
    assert Decimal(demo_costing['total_cost']) == Decimal('6015.00')
    demo_route = client.request('GET', f"/database/products/{demo['id']}/technology/route")
    assert demo_route['nodes'][0]['typical_process_id'] == demo_state['typical_process_id']

    before = _snapshot(TEST_DATABASE)
    repeat = DemoSeeder(client)
    repeat.run()
    assert not repeat.created
    assert _snapshot(TEST_DATABASE) == before


def test_demo_seed_resumes_after_interrupted_variant_creation(app_client, admin_headers):
    client = SeedClient(app_client, admin_headers)
    client.interrupt_variant = True
    with pytest.raises(SeedError, match='Имитированное прерывание'):
        DemoSeeder(client).run()
    before = _snapshot(TEST_DATABASE)
    seed = DemoSeeder(client)
    seed.run()
    assert seed.created == {'configuration_variants': 2, 'orders': 2}
    after = _snapshot(TEST_DATABASE)
    for table in before:
        if table not in {'configuration_variants', 'orders', 'catalog_write_guard'}:
            assert after[table] == before[table]


@pytest.mark.parametrize('base_url', ['http://external.example', 'https://user:password@example.org', 'https://example.org/?token=x'])
def test_seed_rejects_unsafe_urls_before_authentication(base_url):
    with pytest.raises(SeedError):
        ApiClient(base_url, 'admin', 'secret', 30)
