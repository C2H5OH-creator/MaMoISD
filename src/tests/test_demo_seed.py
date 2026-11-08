"""Приёмка настоящего HTTP-seed на PostgreSQL, включая повтор и прерванный запуск."""
from decimal import Decimal

import pytest

from src.demo_seed import ApiClient, BOM_PRODUCTS, CATEGORIES, CONFIGURATION_VARIANTS, DemoSeeder, SeedError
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
