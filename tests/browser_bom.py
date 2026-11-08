"""Необязательная браузерная приёмка BOM. Требует Playwright и локальную БД *_test.

Создаёт и редактирует только демонстрационные записи на указанном локальном API.
Запуск и подготовка данных описаны в docs/2 part/docs/lab5/stage5-check.md.
"""
import argparse
import json
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

import httpx
from playwright.sync_api import expect, sync_playwright


def run(base_url, fixture_path, artifact_dir, chromium):
    assert urlparse(base_url).hostname in {'127.0.0.1', 'localhost'}, 'Нужен локальный тестовый API'
    fixture = json.loads(Path(fixture_path).read_text())
    products = fixture['products']
    with httpx.Client(base_url=base_url, timeout=30) as client:
        assert client.get('/database/info').json()['database'].endswith('_test'), 'Разрешена только БД *_test'
        login = client.post('/auth/login', json={'username':'test_admin','password':'test_admin_password'})
        login.raise_for_status()
        headers = {'Authorization':'Bearer '+login.json()['access_token']}
        root_id = client.get('/database/tree').json()['id']
        tag = uuid4().hex[:8]
        scratch = client.post('/database/products', headers=headers, json=dict(
            name='Проверка UI '+tag, category_id=root_id, price='1', quantity=0, description=None,
        )).json()
        empty_leaf = client.post('/database/products', headers=headers, json=dict(
            name='Новый компонент UI '+tag, category_id=root_id, price='2', quantity=0, description=None,
        )).json()
        unit = next(unit for unit in client.get('/database/measurement-units').json() if unit['short_name'] == 'шт')
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=chromium, args=['--no-sandbox'])
            page = browser.new_page(viewport={'width':1440,'height':1000})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))

            product_names = {product['id']:product['name'] for product in products.values()} | {scratch['id']:scratch['name']}

            def open_product(product_id):
                # Поиск через публичный каталог, а не прямой вызов функции интерфейса.
                page.locator('#searchInput').fill(product_names[product_id])
                page.locator('#applyFiltersButton').click()
                page.locator(f'[data-action="view-bom"][data-id="{product_id}"]').first.click()
                expect(page.locator('#bomStatus')).to_have_text('Расчёт выполнен.')

            def login_ui(username, password):
                page.locator('#loginForm [name="username"]').fill(username)
                page.locator('#loginForm [name="password"]').fill(password)
                page.locator('#loginForm button').click()
                expect(page.locator('#authStatus')).to_contain_text(username)

            page.goto(base_url)
            open_product(products['pc']['id'])
            expect(page.locator('#bomTotalCost')).to_have_text('149\u00a0610,00 ₽')
            expect(page.locator('#bomAdmin')).to_be_hidden()
            page.locator('#bomQuantity').fill('3')
            page.locator('#bomControls button').click()
            expect(page.locator('#bomTotalCost')).to_have_text('448\u00a0830,00 ₽')
            for name, quantity in [('Кабель данных SATA III','6'),('Винты M3 и 6-32','60'),('Arctic MX-6','6'),('Сборка специалистом','3')]:
                row = page.locator('#bomNormsTable tbody tr').filter(has_text=name)
                expect(row.locator('td').nth(1)).to_have_text(quantity)
            tree_row = page.locator('#bomTreeTable tbody tr').filter(has_text='Arctic MX-6')
            expect(tree_row.locator('td').nth(1)).to_have_text('6')
            expect(page.locator('#bomTreeTable')).to_contain_text('Кабель PCIe 8-pin')
            expect(page.locator('#bomTreeTable')).to_contain_text('Антистатическая упаковка')
            expect(page.locator('#bomTreeTable')).to_contain_text('Arctic P12')
            quantity = {'production_quantity':'3'}
            api_result = client.post(f"/database/products/{products['pc']['id']}/bom/calculate", json=quantity).json()
            assert Decimal(api_result['total_cost']) == 448830
            # Проверка форматирования без потери десятичных цифр и поддержки научной записи.
            formatted = page.evaluate("""async () => {
                const {formatDecimal, formatBomMoney} = await import('/static/js/decimal.js');
                return [formatDecimal('1E-14'), formatBomMoney('9999999999989999990000.00000001')];
            }""")
            assert formatted == ['0,00000000000001','9\u00a0999\u00a0999\u00a0999\u00a0989\u00a0999\u00a0990\u00a0000,00000001 ₽'], formatted
            directory = Path(artifact_dir)
            directory.mkdir(parents=True, exist_ok=True)
            page.locator('#bomDialog').screenshot(path=str(directory/'bom-desktop.png'))
            page.set_viewport_size({'width':390,'height':844})
            expect(page.locator('#bomTotalCost')).to_be_visible()
            assert page.locator('#bomDialog').evaluate('(element) => element.scrollWidth <= element.clientWidth')
            page.locator('#bomDialog').screenshot(path=str(directory/'bom-mobile.png'))
            assert page.locator('#bomClose').evaluate('(element) => getComputedStyle(element).color') != 'rgb(255, 255, 255)'
            page.set_viewport_size({'width':1440,'height':1000})
            page.locator('#bomClose').click()
            expect(page.locator('#adminForms')).to_be_hidden()
            login_ui('test_user','test_user_password')
            open_product(products['pc']['id'])
            expect(page.locator('#bomAdmin')).to_be_hidden()
            user_login = client.post('/auth/login',json={'username':'test_user','password':'test_user_password'}).json()
            denied = client.post('/database/bom-items',headers={'Authorization':'Bearer '+user_login['access_token']},json={
                'parent_version_id':fixture['versions']['pc']['id'],'component_version_id':fixture['versions']['cpu']['id'],
                'quantity':'1','unit_id':unit['id'],'reason':'Проверка запрета',
            })
            assert denied.status_code == 403, denied.text
            page.locator('#bomClose').click()
            page.locator('#logoutButton').click()
            login_ui('test_admin','test_admin_password')
            open_product(scratch['id'])
            page.locator('#bomVersionForm [name="reason"]').fill('Создание версии из UI')
            page.locator('#bomVersionForm button').click()
            expect(page.locator('#bomEditor')).to_be_visible()
            expect(page.locator('#bomStatus')).to_have_text('Расчёт выполнен.')
            selected = int(page.locator('#bomVersion').input_value())
            prefix = f'/database/product-versions/{selected}'
            page.locator('#bomComponentSearch').fill('AMD Ryzen 5 7600')
            page.locator('#bomFindComponent').click()
            expect(page.locator('#bomComponentProduct option')).to_have_count(2)
            page.locator('#bomComponentProduct').select_option(str(products['cpu']['id']))
            expect(page.locator('#bomComponentVersion')).to_have_value(str(fixture['versions']['cpu']['id']))
            page.locator('#bomUnit').select_option(str(unit['id']))
            page.locator('#bomItemForm [name="quantity"]').fill('2')
            page.locator('#bomItemForm [name="reason"]').fill('Добавление процессора')
            page.locator('#bomItemSave').click()
            expect(page.locator('#bomDirectItems')).to_contain_text('AMD Ryzen 5 7600')
            row = client.get(prefix+'/items').json()[0]
            assert Decimal(row['quantity']) == 2
            page.locator('#bomDirectItems [data-bom-action="edit"]').click()
            page.locator('#bomItemForm [name="quantity"]').fill('3')
            page.locator('#bomItemForm [name="reason"]').fill('Изменение нормы')
            page.locator('#bomItemSave').click()
            expect(page.locator('#bomDirectItems')).to_contain_text('3 / 1')
            assert Decimal(client.get(prefix+'/items').json()[0]['quantity']) == 3
            # Замена компонента и отказ дублирования проверяются реальным API из форм.
            page.locator('#bomDirectItems [data-bom-action="edit"]').click()
            page.locator('#bomComponentSearch').fill('Samsung 990 PRO')
            page.locator('#bomFindComponent').click()
            expect(page.locator('#bomComponentProduct option')).to_have_count(2)
            page.locator('#bomComponentProduct').select_option(str(products['ssd']['id']))
            expect(page.locator('#bomComponentVersion')).to_have_value(str(fixture['versions']['ssd']['id']))
            page.locator('#bomItemForm [name="reason"]').fill('Замена процессора на SSD')
            page.locator('#bomItemSave').click()
            expect(page.locator('#bomDirectItems')).to_contain_text('Samsung 990 PRO')
            assert client.get(prefix+'/items').json()[0]['component_version_id'] == fixture['versions']['ssd']['id']
            # Ошибка дубликата оставляет прежний состав и историю неизменными.
            history_before = client.get(prefix+'/changes').json()
            page.locator('#bomComponentSearch').fill('Samsung 990 PRO')
            page.locator('#bomFindComponent').click()
            expect(page.locator('#bomComponentProduct option')).to_have_count(2)
            page.locator('#bomComponentProduct').select_option(str(products['ssd']['id']))
            expect(page.locator('#bomComponentVersion')).to_have_value(str(fixture['versions']['ssd']['id']))
            page.locator('#bomUnit').select_option(str(unit['id']))
            page.locator('#bomItemForm [name="reason"]').fill('Повторная позиция')
            page.locator('#bomItemSave').click()
            expect(page.locator('#bomStatus')).to_contain_text('Изменение не сохранено')
            assert client.get(prefix+'/changes').json() == history_before
            assert len(client.get(prefix+'/items').json()) == 1
            page.locator('#bomDirectItems [data-bom-action="delete"]').click()
            page.locator('#bomItemForm [name="reason"]').fill('Удаление позиции')
            page.locator('#bomItemSave').click()
            expect(page.locator('#bomDirectItems .bom-direct-row')).to_have_count(0)
            assert client.get(prefix+'/items').json() == []
            operations = [change['operations'][0]['operation'] for change in client.get(prefix+'/changes').json()]
            assert operations == ['add','change_quantity','replace','remove'], operations
            # Создание ещё одной пустой версии и возврат к предыдущей.
            page.locator('#bomVersionForm [name="reason"]').fill('Второй черновик')
            page.locator('#bomVersionForm button').click()
            expect(page.locator('#bomVersion option')).to_have_count(2)
            # Для нового компонента без версий доступно отдельное явное создание версии.
            expect(page.locator('#bomStatus')).to_have_text('Расчёт выполнен.')
            new_version_id = int(page.locator('#bomVersion').input_value())
            page.locator('#bomComponentSearch').fill(empty_leaf['name'])
            page.locator('#bomFindComponent').click()
            expect(page.locator('#bomComponentProduct option')).to_have_count(2)
            page.locator('#bomComponentProduct').select_option(str(empty_leaf['id']))
            expect(page.locator('#bomComponentVersion')).to_have_value('')
            page.locator('#bomItemForm [name="reason"]').fill('Создание версии компонента')
            page.locator('#bomCreateComponentVersion').click()
            expect(page.locator('#bomComponentVersion')).not_to_have_value('')
            assert len(client.get(f"/database/products/{empty_leaf['id']}/versions").json()) == 1
            page.locator('#bomUnit').select_option(str(unit['id']))
            page.locator('#bomItemSave').click()
            expect(page.locator('#bomDirectItems')).to_contain_text(empty_leaf['name'])
            assert len(client.get(f'/database/product-versions/{new_version_id}/items').json()) == 1
            page.locator('#bomVersion').select_option(str(selected))
            expect(page.locator('#bomStatus')).to_have_text('Расчёт выполнен.')
            expect(page.locator('#bomDirectItems .bom-direct-row')).to_have_count(0)
            page.locator('#bomClose').click()
            open_product(products['cpu']['id'])
            expect(page.locator('#bomReadOnly')).to_be_visible()
            expect(page.locator('#bomEditor')).to_be_hidden()
            assert errors == [], errors
            browser.close()
    print('BOM UI OK: desktop/mobile, 149610/448830, нормы, роли, создание версии, add/edit/replace/delete и история; JS errors=0')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url',default='http://127.0.0.1:18000')
    parser.add_argument('--fixture',required=True)
    parser.add_argument('--artifacts',default='/tmp/mispris-ui-artifacts')
    parser.add_argument('--chromium',default='/usr/bin/chromium')
    args = parser.parse_args()
    run(args.base_url,args.fixture,args.artifacts,args.chromium)
