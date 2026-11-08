"""Приёмка заказов в Chromium; изменения разрешены только на локальном стенде *_test."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

import httpx
from playwright.sync_api import expect, sync_playwright


def run(base_url, fixture_path, artifacts, chromium):
    assert urlparse(base_url).hostname in {'localhost', '127.0.0.1'}
    fixture = json.loads(Path(fixture_path).read_text())
    pc = fixture['products']['pc']
    with httpx.Client(base_url=base_url, timeout=30) as client:
        assert client.get('/database/info').json()['database'].endswith('_test')
        token = client.post('/auth/login', json={'username': 'test_admin', 'password': 'test_admin_password'}).json()['access_token']
        headers = {'Authorization': 'Bearer '+token}
        variants = []
        for ram, cooling in [('32', 'std'), ('64', 'turbo')]:
            response = client.post(f"/database/configuration-templates/{fixture['template']['id']}/variants", headers=headers,
                                   json={'name': ram+' ГБ заказ '+uuid4().hex[:6], 'configuration': dict(ram_gb=ram, cpu_socket='AM5', board_socket='AM5', cooling=cooling)})
            assert response.status_code == 201, response.text
            variants.append(response.json())
        before_count = client.get('/database/orders').json()['total']
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=chromium, args=['--no-sandbox'])
            page = browser.new_page(viewport={'width': 1440, 'height': 1100})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(base_url)
            expect(page.locator('#filterSummary')).to_contain_text('Найдено товаров:')
            page.locator('#loginForm [name="username"]').fill('test_admin')
            page.locator('#loginForm [name="password"]').fill('test_admin_password')
            page.locator('#loginForm button').click()
            expect(page.locator('#authStatus')).to_contain_text('test_admin')
            page.locator('#searchInput').fill(pc['name'])
            page.locator('#applyFiltersButton').click()
            page.locator(f'[data-action="view-bom"][data-id="{pc["id"]}"]').first.click()
            expect(page.locator('#configurationPanel')).to_be_visible()
            expect(page.locator('#orderCreatePanel')).to_be_hidden()
            page.locator('#configurationForm button[type="submit"]').click()
            expect(page.locator('#bomTotalCost')).to_have_text('1\u00a0700,00 ₽')
            expect(page.locator('#orderCreatePanel')).to_be_hidden()
            order_ids = []
            for index, (variant, quantity, cost) in enumerate(zip(variants, ['1', '3'], ['1\u00a0700,00 ₽', '5\u00a0940,00 ₽'])):
                page.locator('#configurationVariants').select_option(str(variant['id']))
                page.locator('#configurationShowVariant').click()
                expect(page.locator('#orderCreatePanel')).to_be_visible()
                expect(page.locator('#orderCreateHint')).to_contain_text(variant['name'])
                expect(page.locator('#orderCreateButton')).to_be_enabled()
                page.locator('#bomQuantity').fill(quantity)
                # Два немедленных клика не должны создавать дубликат, пока первый запрос выполняется.
                page.locator('#orderCreateButton').evaluate('(button) => { button.click(); button.click(); }')
                expect(page.locator('#orderDialog')).to_be_visible()
                expect(page.locator('#orderTotalCost')).to_have_text(cost)
                expect(page.locator('#orderDetails')).to_contain_text(variant['name'])
                order_id = int(page.locator('#orderTitle').inner_text().split('№')[1])
                order_ids.append(order_id)
                tree = page.locator('#orderTreeTable')
                expected_ram = fixture['products'][['ram16', 'ram32'][index]]['name']
                unexpected_ram = fixture['products'][['ram32', 'ram16'][index]]['name']
                expect(tree).to_contain_text(expected_ram)
                expect(tree).not_to_contain_text(unexpected_ram)
                expect(page.locator('#orderNormsTable')).to_contain_text(expected_ram)
                if index == 1:
                    expect(page.locator('#orderServicesCost')).to_have_text('60,00 ₽')
                    directory = Path(artifacts)
                    directory.mkdir(parents=True, exist_ok=True)
                    page.locator('#orderDialog').screenshot(path=str(directory/'orders-desktop.png'))
                    page.set_viewport_size({'width': 390, 'height': 844})
                    page.locator('#orderDialog').screenshot(path=str(directory/'orders-mobile.png'))
                    page.set_viewport_size({'width': 1440, 'height': 1100})
                page.locator('#orderClose').click()
            assert client.get('/database/orders').json()['total'] == before_count+2
            page.locator('#bomClose').click()
            page.locator('#logoutButton').click()
            page.reload()
            expect(page.locator('#ordersStatus')).to_contain_text('Выберите заказ')
            page.locator(f'[data-order-id="{order_ids[1]}"]').click()
            expect(page.locator('#orderTotalCost')).to_have_text('5\u00a0940,00 ₽')
            page.locator('#orderClose').click()
            # Обычному пользователю доступен просмотр, создание скрыто и запрещено API.
            page.locator('#loginForm [name="username"]').fill('test_user')
            page.locator('#loginForm [name="password"]').fill('test_user_password')
            page.locator('#loginForm button').click()
            expect(page.locator('#authStatus')).to_contain_text('test_user')
            page.locator('#searchInput').fill(pc['name'])
            page.locator('#applyFiltersButton').click()
            page.locator(f'[data-action="view-bom"][data-id="{pc["id"]}"]').first.click()
            page.locator('#configurationVariants').select_option(str(variants[1]['id']))
            page.locator('#configurationShowVariant').click()
            expect(page.locator('#configurationMessage')).to_contain_text('Сохранённый вариант')
            expect(page.locator('#orderCreatePanel')).to_be_hidden()
            assert errors == [], errors
            browser.close()
    print('Orders UI OK: два заказа 32/64 ГБ, партия 3, дерево и нормы, защита от двойного клика, повторный просмотр после reload, роли; JS errors=0')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url', default='http://127.0.0.1:18000')
    parser.add_argument('--fixture', required=True)
    parser.add_argument('--artifacts', default='/tmp/mispris-ui-artifacts')
    parser.add_argument('--chromium', default='/usr/bin/chromium')
    args = parser.parse_args()
    run(args.base_url, args.fixture, args.artifacts, args.chromium)
