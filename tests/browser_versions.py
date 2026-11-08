"""Приёмка этапа 6 через Chromium, только локальный стенд *_test."""
import argparse
import json
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

import httpx
from playwright.sync_api import expect, sync_playwright


def run(base_url, fixture_path, artifacts, chromium):
    assert urlparse(base_url).hostname in {'localhost','127.0.0.1'}
    fixture = json.loads(Path(fixture_path).read_text())
    products, versions = fixture['products'],fixture['versions']
    with httpx.Client(base_url=base_url,timeout=30) as client:
        assert client.get('/database/info').json()['database'].endswith('_test')
        login = client.post('/auth/login',json={'username':'test_admin','password':'test_admin_password'}).json()
        headers = {'Authorization':'Bearer '+login['access_token']}
        # Фикстура создаёт версии снизу вверх: листья, вложенные комплекты, ПК.
        for version in versions.values():
            current = client.get(f"/database/product-versions/{version['id']}").json()
            if current['status'] == 'draft':
                response = client.post(f"/database/product-versions/{version['id']}/approve",headers=headers,json={'reason':'Утверждение демо снизу вверх'})
                assert response.status_code == 200,response.text
        source_id = versions['pc']['id']
        root_id = products['pc']['id']
        calc_url = f'/database/products/{root_id}/bom/calculate'
        baseline = client.post(calc_url,json={'version_id':source_id}).json()
        old_total = Decimal(baseline['total_cost'])
        old_ssd = next(item for item in baseline['items'] if item['product']['id']==products['ssd']['id'])
        new_total = old_total - Decimal(old_ssd['line_cost']) + Decimal(old_ssd['quantity'])*Decimal('21990')
        def money(value):
            whole, _, fraction = format(value,'f').partition('.')
            return format(int(whole),',').replace(',', '\u00a0') + ',' + fraction.rstrip('0').ljust(2,'0') + ' ₽' 
        name = 'SSD для версии 2 '+uuid4().hex[:8]
        product = client.post('/database/products',headers=headers,json=dict(
            name=name,category_id=products['ssd']['category_id'],price='21990',quantity=1,description=None,
        )).json()
        version = client.post('/database/product-versions',headers=headers,json={'product_id':product['id'],'reason':'Замена SSD'}).json()
        response = client.post(f"/database/product-versions/{version['id']}/approve",headers=headers,json={'reason':'Проверка SSD'})
        assert response.status_code == 200,response.text
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=chromium,args=['--no-sandbox'])
            page = browser.new_page(viewport={'width':1440,'height':1100})
            errors = []
            page.on('pageerror',lambda error: errors.append(str(error)))
            page.goto(base_url)
            page.locator('#loginForm [name="username"]').fill('test_admin')
            page.locator('#loginForm [name="password"]').fill('test_admin_password')
            page.locator('#loginForm button').click()
            expect(page.locator('#authStatus')).to_contain_text('test_admin')
            page.locator('#searchInput').fill('Игровой компьютер')
            page.locator('#applyFiltersButton').click()
            page.locator(f'[data-action="view-bom"][data-id="{root_id}"]').first.click()
            expect(page.locator('#bomStatus')).to_have_text('Расчёт выполнен.')
            page.locator('#bomVersion').select_option(str(source_id))
            expect(page.locator('#bomTotalCost')).to_have_text(money(old_total))
            expect(page.locator('#bomEditor')).to_be_hidden()
            page.locator('#bomVersionForm [name="reason"]').fill('Новая версия с заменой SSD')
            page.locator('#bomCloneVersion').click()
            expect(page.locator('#bomEditor')).to_be_visible()
            expect(page.locator('#bomStatus')).to_have_text('Расчёт выполнен.')
            draft_id = int(page.locator('#bomVersion').input_value())
            assert draft_id != source_id
            direct = page.locator('#bomDirectItems .bom-direct-row').filter(has_text='Samsung 990 PRO')
            direct.locator('[data-bom-action="edit"]').click()
            page.locator('#bomComponentSearch').fill(name)
            page.locator('#bomFindComponent').click()
            expect(page.locator('#bomComponentProduct option')).to_have_count(2)
            page.locator('#bomComponentProduct').select_option(str(product['id']))
            expect(page.locator('#bomComponentVersion')).to_have_value(str(version['id']))
            page.locator('#bomItemForm [name="reason"]').fill('SSD заменён на новую модель')
            page.locator('#bomItemSave').click()
            expect(page.locator('#bomTotalCost')).to_have_text(money(new_total))
            page.locator('#bomVersionForm [name="reason"]').fill('Утверждение новой версии ПК')
            page.locator('#bomApproveVersion').click()
            expect(page.locator('#bomReadOnly')).to_be_visible()
            expect(page.locator('#bomEditor')).to_be_hidden()
            page.locator('#bomNoteForm [name="description"]').fill('Контрольный расчёт проверен')
            page.locator('#bomNoteForm [name="reason"]').fill('Приёмка')
            page.locator('#bomNoteForm button').click()
            expect(page.locator('#bomStatus')).to_have_text('Расчёт выполнен.')
            page.locator('#bomHistory summary').click()
            expect(page.locator('#bomHistoryEntries')).to_contain_text('Контрольный расчёт проверен')
            expect(page.locator('#bomHistoryEntries')).to_contain_text('замена')
            page.locator('#bomVersion').select_option(str(source_id))
            expect(page.locator('#bomTotalCost')).to_have_text(money(old_total))
            expect(page.locator('#bomTreeTable')).to_contain_text('Samsung 990 PRO')
            assert client.post(calc_url,json={'version_id':source_id}).json() == baseline
            page.locator('#bomVersion').select_option(str(draft_id))
            expect(page.locator('#bomTotalCost')).to_have_text(money(new_total))
            expect(page.locator('#bomTreeTable')).to_contain_text(name)
            before = client.post(calc_url,json={'version_id':draft_id}).json()
            # Каталожная цена меняется, а зафиксированная цена версии остаётся прежней.
            response = client.patch(f"/database/products/{product['id']}",headers=headers,json=dict(
                name=name,price='77777',quantity=1,description=None,parameter_values=[],
            ))
            assert response.status_code == 200,response.text
            page.locator('#bomControls button').click()
            expect(page.locator('#bomTotalCost')).to_have_text(money(new_total))
            assert client.post(calc_url,json={'version_id':draft_id}).json() == before
            history = client.get(f'/database/products/{root_id}/changes').json()
            assert any(change['product_version_id']==draft_id and change['operations'][0]['operation']=='replace' for change in history)
            assert errors == [],errors
            directory=Path(artifacts)
            directory.mkdir(parents=True,exist_ok=True)
            page.locator('#bomDialog').screenshot(path=str(directory/'versions-desktop.png'))
            page.set_viewport_size({'width':390,'height':844})
            page.locator('#bomDialog').screenshot(path=str(directory/'versions-mobile.png'))
            browser.close()
    print(f'Versions UI OK: approve/copy/replace/note/history, v1={old_total}, новая версия={new_total}, неизменность после изменения каталога; JS errors=0')


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--base-url',default='http://127.0.0.1:18000')
    parser.add_argument('--fixture',required=True)
    parser.add_argument('--artifacts',default='/tmp/mispris-ui-artifacts')
    parser.add_argument('--chromium',default='/usr/bin/chromium')
    args=parser.parse_args()
    run(args.base_url,args.fixture,args.artifacts,args.chromium)
