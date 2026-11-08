"""Браузерная приёмка конфигуратора на локальном стенде *_test.

Фикстура — результат build_configuration_fixture из test_configuration.py.
"""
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
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=chromium, args=['--no-sandbox'])
            page = browser.new_page(viewport={'width': 1440, 'height': 1100})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(base_url)
            expect(page.locator('#filterSummary')).to_contain_text('Найдено товаров:')
            page.locator('#searchInput').fill(pc['name'])
            page.locator('#applyFiltersButton').click()
            page.locator(f'[data-action="view-bom"][data-id="{pc["id"]}"]').first.click()
            expect(page.locator('#configurationPanel')).to_be_visible()
            expect(page.locator('#configurationSave')).to_be_hidden()
            fields = page.locator('#configurationForm')
            fields.locator('[name="ram_gb"]').select_option('32')
            fields.locator('[name="cpu_socket"]').select_option('AM5')
            fields.locator('[name="board_socket"]').select_option('AM5')
            fields.locator('[name="cooling"]').select_option('std')
            fields.locator('button[type="submit"]').click()
            expect(page.locator('#bomTotalCost')).to_have_text('1\u00a0700,00 ₽')
            expect(page.locator('#bomTreeTable')).to_contain_text(fixture['products']['ram16']['name'])
            expect(page.locator('#bomTreeTable')).not_to_contain_text(fixture['products']['ram32']['name'])
            fields.locator('[name="board_socket"]').select_option('LGA1700')
            fields.locator('button[type="submit"]').click()
            expect(page.locator('#bomStatus')).to_contain_text('совместимый сокет')
            expect(page.locator('#bomResults')).to_be_hidden()
            fields.locator('[name="board_socket"]').select_option('AM5')
            fields.locator('[name="ram_gb"]').select_option('64')
            fields.locator('button[type="submit"]').click()
            expect(page.locator('#bomStatus')).to_contain_text('Запрещённая комбинация')
            expect(page.locator('#bomResults')).to_be_hidden()
            fields.locator('[name="cooling"]').select_option('turbo')
            fields.locator('button[type="submit"]').click()
            expect(page.locator('#bomTotalCost')).to_have_text('1\u00a0980,00 ₽')
            expect(page.locator('#bomTreeTable')).to_contain_text(fixture['products']['ram32']['name'])
            expect(page.locator('#bomTreeTable')).not_to_contain_text(fixture['products']['ram16']['name'])
            page.locator('#bomClose').click()
            page.locator('#loginForm [name="username"]').fill('test_user')
            page.locator('#loginForm [name="password"]').fill('test_user_password')
            page.locator('#loginForm button').click()
            expect(page.locator('#authStatus')).to_contain_text('test_user')
            page.locator(f'[data-action="view-bom"][data-id="{pc["id"]}"]').first.click()
            expect(page.locator('#configurationPanel')).to_be_visible()
            expect(page.locator('#configurationSave')).to_be_hidden()
            page.locator('#bomClose').click()
            page.locator('#logoutButton').click()
            page.locator('#loginForm [name="username"]').fill('test_admin')
            page.locator('#loginForm [name="password"]').fill('test_admin_password')
            page.locator('#loginForm button').click()
            expect(page.locator('#authStatus')).to_contain_text('test_admin')
            page.locator(f'[data-action="view-bom"][data-id="{pc["id"]}"]').first.click()
            expect(page.locator('#configurationSave')).to_be_visible()
            for ram, cooling, cost in [('32', 'std', '1\u00a0700,00 ₽'), ('64', 'turbo', '1\u00a0980,00 ₽')]:
                fields.locator('[name="ram_gb"]').select_option(ram)
                fields.locator('[name="cooling"]').select_option(cooling)
                page.locator('#configurationName').fill(f'{ram} ГБ браузер '+uuid4().hex[:6])
                page.locator('#configurationSaveButton').click()
                expect(page.locator('#configurationMessage')).to_contain_text('Вариант сохранён')
                expect(page.locator('#bomTotalCost')).to_have_text(cost)
                expect(page.locator('#bomAdmin')).to_be_hidden()
            variant_id = page.locator('#configurationVariants').input_value()
            page.locator('#bomQuantity').fill('3')
            page.locator('#bomControls button[type="submit"]').click()
            expect(page.locator('#bomTotalCost')).to_have_text('5\u00a0940,00 ₽')
            page.locator('#configurationReset').click()
            expect(page.locator('#bomStatus')).to_have_text('Расчёт выполнен.')
            expect(page.locator('#bomAdmin')).to_be_visible()
            page.locator('#configurationVariants').select_option(variant_id)
            page.locator('#configurationShowVariant').click()
            expect(page.locator('#bomTotalCost')).to_have_text('5\u00a0940,00 ₽')
            expect(page.locator('#configurationMessage')).to_contain_text('Сохранённый вариант')
            directory = Path(artifacts)
            directory.mkdir(parents=True, exist_ok=True)
            page.locator('#bomDialog').screenshot(path=str(directory/'configuration-desktop.png'))
            page.set_viewport_size({'width': 390, 'height': 844})
            page.locator('#bomDialog').screenshot(path=str(directory/'configuration-mobile.png'))
            assert errors == [], errors
            browser.close()
    print('Configuration UI OK: 32/64 ГБ, ограничения, visitor/user/admin, сохранение, повторное открытие, партия 3; JS errors=0')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url', default='http://127.0.0.1:18000')
    parser.add_argument('--fixture', required=True)
    parser.add_argument('--artifacts', default='/tmp/mispris-ui-artifacts')
    parser.add_argument('--chromium', default='/usr/bin/chromium')
    args = parser.parse_args()
    run(args.base_url, args.fixture, args.artifacts, args.chromium)
