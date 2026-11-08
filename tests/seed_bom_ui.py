"""Демонстрационный ПК для браузерной приёмки; только пустой каталог локальной БД *_test."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlparse

import httpx

from src.tests.conftest import ApiActions
from src.tests.test_bom_calculation import demo_pc


class SeedApi(ApiActions):
    def create_unit(self, full_name='Ватты', short_name='Вт'):
        units = self.client.get('/database/measurement-units').json()
        existing = next((unit for unit in units if unit['short_name'] == short_name), None)
        return existing or super().create_unit(full_name, short_name)


def seed(base_url, output):
    if urlparse(base_url).hostname not in {'127.0.0.1', 'localhost'}:
        raise SystemExit('Нужен локальный тестовый API')
    with httpx.Client(base_url=base_url, timeout=30) as client:
        response = client.get('/database/info')
        response.raise_for_status()
        info = response.json()
        if not info['database'].endswith('_test') or info['products_count'] != 0:
            raise SystemExit('Нужна отдельная БД *_test с пустым каталогом изделий')
        login = client.post('/auth/login', json={'username':'test_admin','password':'test_admin_password'})
        login.raise_for_status()
        headers = {'Authorization':'Bearer '+login.json()['access_token']}
        root = client.get('/database/tree').json()
        products, versions, physical, services = demo_pc.__wrapped__(SeedApi(client,headers),client,headers,root)
        # Контрактные тесты специально завышают цены узлов для проверки повторного учёта.
        # На ручном стенде показываем каталожные цены из контрольного примера.
        for key, price in [('cooling','4980'),('cables','3160'),('fasteners','1720'),('packaging','450'),('pc','149610')]:
            product = products[key]
            response = client.patch(f"/database/products/{product['id']}",headers=headers,json={
                'name':product['name'],'price':price,'quantity':product['quantity'],
                'description':product['description'],'parameter_values':product['parameter_values'],
                'product_kind':'assembly',
            })
            response.raise_for_status()
            products[key] = response.json()
        Path(output).write_text(json.dumps(dict(products=products,versions=versions,physical=physical,services=services),ensure_ascii=False))
        print(f'Демонстрационный ПК создан, id={products["pc"]["id"]}; данные приёмки: {output}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url',default='http://127.0.0.1:18000')
    parser.add_argument('--output',default='/tmp/mispris-ui-fixture.json')
    args = parser.parse_args()
    seed(args.base_url,args.output)
