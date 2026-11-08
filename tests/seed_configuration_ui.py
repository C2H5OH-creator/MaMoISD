"""Отдельный типовой ПК для ручной проверки этапа 8; только локальная БД *_test."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

import httpx

from src.tests.test_configuration import build_configuration_fixture


def seed(base_url: str, output: str) -> None:
    if urlparse(base_url).hostname not in {'localhost', '127.0.0.1'}:
        raise SystemExit('Нужен локальный тестовый API')
    with httpx.Client(base_url=base_url, timeout=30) as client:
        info = client.get('/database/info')
        info.raise_for_status()
        if not info.json()['database'].endswith('_test'):
            raise SystemExit('Нужна отдельная БД *_test')
        login = client.post('/auth/login', json={'username': 'test_admin', 'password': 'test_admin_password'})
        login.raise_for_status()
        headers = {'Authorization': 'Bearer '+login.json()['access_token']}
        root = client.get('/database/tree').json()
        fixture = build_configuration_fixture(client, headers, root['id'], ' конфигуратор '+uuid4().hex[:6])
        Path(output).write_text(json.dumps(fixture, ensure_ascii=False), encoding='utf-8')
        print(f"Создан {fixture['products']['pc']['name']}, id={fixture['products']['pc']['id']}; фикстура: {output}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url', default='http://127.0.0.1:18000')
    parser.add_argument('--output', default='/tmp/mispris-config-fixture.json')
    args = parser.parse_args()
    seed(args.base_url, args.output)
