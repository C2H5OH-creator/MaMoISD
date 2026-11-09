"""Приёмка демонстрационного набора из test.py в Chromium; только локальный стенд *_test."""
import argparse
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse

import httpx
from playwright.sync_api import expect, sync_playwright

NBSP = chr(160)


def money(value: str) -> str:
    """Формат денежной строки интерфейса: разряды через неразрывный пробел."""
    whole, fraction = format(Decimal(value).quantize(Decimal("0.01")), "f").split(".")
    sign = ""
    if whole.startswith("-"):
        sign, whole = "-", whole[1:]
    groups = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    parts = [sign + (whole or "0"), *groups]
    return NBSP.join(parts) + f",{fraction} ₽"


def find_demo_pc(client, name="Игровой компьютер"):
    offset, matches = 0, []
    while True:
        page = client.post('/database/products/search', json={'filters': [], 'limit': 100, 'offset': offset, 'sort': 'default'}).json()
        matches += [item for item in page['items'] if item['name'] == name]
        offset += len(page['items'])
        if offset >= page['total'] or not page['items']:
            break
    assert len(matches) == 1, f'Ожидалось одно изделие «{name}», найдено {len(matches)}'
    return matches[0]


def run(base_url, artifacts, chromium, admin, user):
    assert urlparse(base_url).hostname in {'localhost', '127.0.0.1'}
    with httpx.Client(base_url=base_url, timeout=30) as client:
        assert client.get('/database/info').json()['database'].endswith('_test')
        pc = find_demo_pc(client)
        typical = find_demo_pc(client, "Типовой игровой компьютер")
        token = client.post('/auth/login', json={'username': admin[0], 'password': admin[1]}).json()['access_token']
        headers = {'Authorization': 'Bearer '+token}
        templates = client.get(f'/database/products/{typical["id"]}/configuration-templates', headers=headers).json()
        assert len(templates) == 1, templates
        variants = {variant['name']: variant['id'] for variant in client.get(
            f"/database/configuration-templates/{templates[0]['id']}/variants").json()}
        assert len(variants) == 2, variants
        before = client.get('/database/orders').json()['total']
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=chromium, args=['--no-sandbox'])
            page = browser.new_page(viewport={'width': 1440, 'height': 1100})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(base_url)
            expect(page.locator('#filterSummary')).to_contain_text('Найдено товаров:')
            page.locator('#loginForm [name="username"]').fill(admin[0])
            page.locator('#loginForm [name="password"]').fill(admin[1])
            page.locator('#loginForm button').click()
            expect(page.locator('#authStatus')).to_contain_text(admin[0])
            # Каталог → сборочный ПК → дерево состава с двумя уровнями и контрольным итогом.
            page.locator('#searchInput').fill('Игровой компьютер')
            page.locator('#applyFiltersButton').click()
            page.locator(f'[data-action="view-bom"][data-id="{pc["id"]}"]').first.click()
            expect(page.locator('#bomStatus')).to_have_text('Расчёт выполнен.')
            expect(page.locator('#bomTreeTable')).to_contain_text('Кабельный комплект')
            expect(page.locator('#bomTreeTable')).to_contain_text('Arctic MX-6 1 г')
            expect(page.locator('#bomComponentsCost')).to_have_text(money('145610'))
            expect(page.locator('#bomServicesCost')).to_have_text(money('4000'))
            expect(page.locator('#bomTotalCost')).to_have_text(money('149610'))
            # Выбор количества выпуска: три ПК.
            page.locator('#bomQuantity').fill('3')
            page.locator('#bomControls button[type="submit"]').click()
            expect(page.locator('#bomTotalCost')).to_have_text(money('448830'))
            expect(page.locator('#bomNormsTable')).to_contain_text('Arctic MX-6 1 г')
            page.locator('#bomQuantity').fill('1')
            page.locator('#bomControls button[type="submit"]').click()
            expect(page.locator('#bomTotalCost')).to_have_text(money('149610'))
            page.locator('#bomClose').click()
            page.locator(f'[data-action="view-bom"][data-id="{typical["id"]}"]').first.click()
            expect(page.locator('#configurationPanel')).to_be_visible()
            # Выбор конфигурации: сохранённые варианты пересчитывают состав.
            for name, cost in [('32 ГБ, стандартная', money('149610')), ('64 ГБ, расширенная', money('162980'))]:
                page.locator('#configurationVariants').select_option(str(variants[name]))
                page.locator('#configurationShowVariant').click()
                expect(page.locator('#configurationMessage')).to_contain_text('Сохранённый вариант')
                expect(page.locator('#bomTotalCost')).to_have_text(cost)
            expect(page.locator('#orderCreatePanel')).to_be_visible()
            # Поля после показа сохранённого варианта не должны маскировать старый заказ.
            page.locator('#configurationFields select').first.select_option(index=0)
            expect(page.locator('#orderCreatePanel')).to_be_hidden()
            expect(page.locator('#bomResults')).to_be_hidden()
            page.locator('#configurationVariants').select_option(str(variants['64 ГБ, расширенная']))
            page.locator('#configurationShowVariant').click()
            expect(page.locator('#configurationMessage')).to_contain_text('Сохранённый вариант')
            # Создание заказа на выбранный вариант с выпуском 2.
            page.locator('#bomQuantity').fill('2')
            expect(page.locator('#bomResults')).to_be_hidden()
            expect(page.locator('#orderCreateButton')).to_be_disabled()
            page.locator('#bomControls button[type="submit"]').click()
            expect(page.locator('#bomTotalCost')).to_have_text(money('325960'))
            page.locator('#orderCreateButton').evaluate('(button) => { button.click(); button.click(); }')
            expect(page.locator('#orderDialog')).to_be_visible()
            expect(page.locator('#orderTotalCost')).to_have_text(money('325960'))
            expect(page.locator('#orderTreeTable')).to_contain_text('Corsair DDR5 32 ГБ (один модуль)')
            expect(page.locator('#orderTreeTable')).not_to_contain_text('Kingston DDR5 16 ГБ (один модуль)')
            expect(page.locator('#orderNormsTable')).to_contain_text('Arctic MX-6 1 г')
            order_id = int(page.locator('#orderTitle').inner_text().split('№')[1])
            page.locator('#orderClose').click()
            assert client.get('/database/orders').json()['total'] == before+1
            # Просмотр спецификации заказа из раздела заказов после закрытия диалога.
            page.locator('#bomClose').click()
            page.locator('#logoutButton').click()
            page.reload()
            expect(page.locator('#ordersStatus')).to_contain_text('Выберите заказ')
            page.locator(f'[data-order-id="{order_id}"]').click()
            expect(page.locator('#orderTotalCost')).to_have_text(money('325960'))
            page.locator('#orderClose').click()
            # Обычному пользователю доступен просмотр; создание заказа скрыто и запрещено API.
            page.locator('#loginForm [name="username"]').fill(user[0])
            page.locator('#loginForm [name="password"]').fill(user[1])
            page.locator('#loginForm button').click()
            expect(page.locator('#authStatus')).to_contain_text(user[0])
            page.locator('#searchInput').fill('Игровой компьютер')
            page.locator('#applyFiltersButton').click()
            page.locator(f'[data-action="view-bom"][data-id="{typical["id"]}"]').first.click()
            page.locator('#configurationVariants').select_option(str(variants['64 ГБ, расширенная']))
            page.locator('#configurationShowVariant').click()
            expect(page.locator('#configurationMessage')).to_contain_text('Сохранённый вариант')
            expect(page.locator('#orderCreatePanel')).to_be_hidden()
            assert errors == [], errors
            if artifacts:
                directory = Path(artifacts)
                directory.mkdir(parents=True, exist_ok=True)
                page.locator('#bomDialog').screenshot(path=str(directory/'demo-desktop.png'))
                page.set_viewport_size({'width': 390, 'height': 844})
                page.locator('#bomDialog').screenshot(path=str(directory/'demo-mobile.png'))
            browser.close()
    print('Demo UI OK: каталог → ПК → дерево 149 610 ₽ → количество 3 → 448 830 ₽ → варианты → заказ 325 960 ₽ → спецификация заказа → роли; JS errors=0')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url', default='http://127.0.0.1:18002')
    parser.add_argument('--artifacts', default='/tmp/mispris-ui-artifacts')
    parser.add_argument('--chromium', default='/usr/bin/chromium')
    parser.add_argument('--admin', nargs=2, default=('test_admin', 'test_admin_password'), metavar=('LOGIN', 'PASSWORD'))
    parser.add_argument('--user', nargs=2, default=('test_user', 'test_user_password'), metavar=('LOGIN', 'PASSWORD'))
    args = parser.parse_args()
    run(args.base_url, args.artifacts, args.chromium, args.admin, args.user)
