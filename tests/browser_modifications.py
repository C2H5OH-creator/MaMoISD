"""Браузерная приёмка модификаций на локальном стенде *_test."""
import argparse
import json
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

import httpx
from playwright.sync_api import expect, sync_playwright


def money(value):
    whole, _, fraction = format(value,'f').partition('.')
    return format(int(whole),',').replace(',', '\u00a0')+','+fraction.rstrip('0').ljust(2,'0')+' ₽'


def run(base_url,fixture_path,artifacts,chromium):
    assert urlparse(base_url).hostname in {'localhost','127.0.0.1'}
    fixture=json.loads(Path(fixture_path).read_text())
    products,versions=fixture['products'],fixture['versions']
    with httpx.Client(base_url=base_url,timeout=30) as client:
        assert client.get('/database/info').json()['database'].endswith('_test')
        token=client.post('/auth/login',json={'username':'test_admin','password':'test_admin_password'}).json()['access_token']
        headers={'Authorization':'Bearer '+token}
        for version in versions.values():
            if client.get(f"/database/product-versions/{version['id']}").json()['status']=='draft':
                response=client.post(f"/database/product-versions/{version['id']}/approve",headers=headers,json={'reason':'Утверждение тестовой базы'})
                assert response.status_code==200,response.text
        base_id,base_product_id=versions['pc']['id'],products['pc']['id']
        baseline=client.post(f'/database/products/{base_product_id}/bom/calculate',json={'version_id':base_id}).json()
        source_tree=client.get(f'/database/products/{base_product_id}/bom',params={'version_id':base_id}).json()
        source_history=client.get(f'/database/product-versions/{base_id}/changes').json()
        old_ram=next(item for item in baseline['items'] if item['product']['id']==products['ram']['id'])
        tag=uuid4().hex[:8]
        ram_name='Комплект памяти 64 ГБ UI '+tag
        ram=client.post('/database/products',headers=headers,json=dict(name=ram_name,category_id=products['ram']['category_id'],price='21990',quantity=0,description=None)).json()
        ram_version=client.post('/database/product-versions',headers=headers,json={'product_id':ram['id'],'reason':'Комплект 64 ГБ'}).json()
        response=client.post(f"/database/product-versions/{ram_version['id']}/approve",headers=headers,json={'reason':'Утверждение памяти'})
        assert response.status_code==200,response.text
        expected=Decimal(baseline['total_cost'])-Decimal(old_ram['line_cost'])+Decimal(old_ram['quantity'])*Decimal('21990')
        packaging_cost=sum(Decimal(item['line_cost']) for item in baseline['items'] if item['product']['id'] in {products['box']['id'],products['bag']['id']})
        name='Игровой компьютер с 64 ГБ RAM '+tag
        with sync_playwright() as playwright:
            browser=playwright.chromium.launch(executable_path=chromium,args=['--no-sandbox'])
            page=browser.new_page(viewport={'width':1440,'height':1100})
            errors=[]
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.goto(base_url)
            page.locator('#loginForm [name="username"]').fill('test_admin')
            page.locator('#loginForm [name="password"]').fill('test_admin_password')
            page.locator('#loginForm button').click()
            expect(page.locator('#authStatus')).to_contain_text('test_admin')
            page.locator('#searchInput').fill('Игровой компьютер')
            page.locator('#applyFiltersButton').click()
            page.locator(f'[data-action="view-bom"][data-id="{base_product_id}"]').first.click()
            expect(page.locator('#bomStatus')).to_have_text('Расчёт выполнен.')
            page.locator('#bomVersion').select_option(str(base_id))
            expect(page.locator('#bomTotalCost')).to_have_text(money(Decimal(baseline['total_cost'])))
            page.locator('#bomModificationForm [name="name"]').fill(name)
            page.locator('#bomModificationForm [name="reason"]').fill('Независимая комплектация 64 ГБ')
            page.locator('#bomModificationForm button').click()
            expect(page.locator('#bomTitle')).to_have_text(name)
            expect(page.locator('#bomStatus')).to_have_text('Расчёт выполнен.')
            expect(page.locator('#bomTotalCost')).to_have_text(money(Decimal(baseline['total_cost'])))
            modification_version_id=int(page.locator('#bomVersion').input_value())
            modification=client.get(f'/database/product-versions/{modification_version_id}').json()
            modification_product_id=modification['product_id']
            assert modification['base_version_id']==base_id and modification['source_version_id'] is None
            assert client.get(f'/database/products/{modification_product_id}').json()['quantity']==0
            copied=client.get(f'/database/product-versions/{modification_version_id}/items').json()
            assert all(row['is_base'] for row in copied)
            direct=page.locator('#bomDirectItems .bom-direct-row').filter(has_text=products['ram']['name'])
            direct.locator('[data-bom-action="edit"]').click()
            page.locator('#bomComponentSearch').fill(ram_name)
            page.locator('#bomFindComponent').click()
            expect(page.locator('#bomComponentProduct option')).to_have_count(2)
            page.locator('#bomComponentProduct').select_option(str(ram['id']))
            expect(page.locator('#bomComponentVersion')).to_have_value(str(ram_version['id']))
            page.locator('#bomItemForm [name="reason"]').fill('Замена памяти на 64 ГБ')
            page.locator('#bomItemSave').click()
            expect(page.locator('#bomTotalCost')).to_have_text(money(expected))
            expect(page.locator('#bomDirectItems .bom-direct-row').filter(has_text=ram_name)).to_contain_text('из базы')
            packaging=page.locator('#bomDirectItems .bom-direct-row').filter(has_text='Упаковочный комплект')
            packaging.locator('[data-bom-action="delete"]').click()
            page.locator('#bomItemForm [name="reason"]').fill('Поставка без упаковки')
            page.locator('#bomItemSave').click()
            expected-=packaging_cost
            expect(page.locator('#bomTotalCost')).to_have_text(money(expected))
            calc=client.post(f'/database/products/{modification_product_id}/bom/calculate',json={}).json()
            assert Decimal(calc['total_cost'])==expected
            assert not {products['box']['id'],products['bag']['id']} & {row['product']['id'] for row in calc['items']}
            assert client.post(f'/database/products/{base_product_id}/bom/calculate',json={'version_id':base_id}).json()==baseline
            assert client.get(f'/database/products/{base_product_id}/bom',params={'version_id':base_id}).json()==source_tree
            assert client.get(f'/database/product-versions/{base_id}/changes').json()==source_history
            page.locator('#bomBaseLink').click()
            expect(page.locator('#bomTitle')).to_have_text(products['pc']['name'])
            expect(page.locator('#bomVersion')).to_have_value(str(base_id))
            expect(page.locator('#bomTotalCost')).to_have_text(money(Decimal(baseline['total_cost'])))
            page.locator('#bomClose').click()
            page.locator(f'[data-action="view-bom"][data-id="{modification_product_id}"]').first.click()
            expect(page.locator('#bomTotalCost')).to_have_text(money(expected))
            directory=Path(artifacts)
            directory.mkdir(parents=True,exist_ok=True)
            page.locator('#bomDialog').screenshot(path=str(directory/'modification-desktop.png'))
            page.set_viewport_size({'width':390,'height':844})
            page.locator('#bomDialog').screenshot(path=str(directory/'modification-mobile.png'))
            assert errors==[],errors
            browser.close()
    print('Modifications UI OK: отдельное изделие 64 ГБ, замена и удаление, неизменность базы, переход на конкретную базовую версию; JS errors=0')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--base-url',default='http://127.0.0.1:18000')
    parser.add_argument('--fixture',required=True)
    parser.add_argument('--artifacts',default='/tmp/mispris-ui-artifacts')
    parser.add_argument('--chromium',default='/usr/bin/chromium')
    args=parser.parse_args()
    run(args.base_url,args.fixture,args.artifacts,args.chromium)
