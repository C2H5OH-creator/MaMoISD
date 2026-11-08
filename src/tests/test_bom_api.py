from decimal import Decimal
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest


@pytest.fixture
def catalog(api, root_category, app_client, admin_headers):
    products = [api.create_product(root_category["id"], name) for name in ("A", "B", "C")]
    unit = api.create_unit("Штуки", "шт")
    versions = []
    for product in products:
        response = app_client.post("/database/product-versions", headers=admin_headers,
                                   json={"product_id": product["id"], "reason": "Создание"})
        assert response.status_code == 201, response.text
        versions.append(response.json())
    return products, versions, unit


def item_payload(parent, component, unit, **overrides):
    return dict(parent_version_id=parent["id"], component_version_id=component["id"],
                quantity="2.5", for_quantity="1", unit_id=unit["id"], position=0,
                reason="Тестовая спецификация") | overrides


def test_bom_crud_history_and_public_reads(app_client, admin_headers, catalog):
    products, (a, b, c), unit = catalog
    payload = item_payload(a, b, unit)
    response = app_client.post("/database/bom-items", json=payload, headers=admin_headers)
    assert response.status_code == 201, response.text
    item = response.json()
    assert Decimal(item["quantity"]) == Decimal("2.5")
    items_url = f"/database/product-versions/{a['id']}/items"
    history_url = f"/database/product-versions/{a['id']}/changes"
    assert app_client.get(items_url).json()[0]["id"] == item["id"]
    patch = {key: value for key, value in payload.items() if key != "parent_version_id"}
    response = app_client.patch(f"/database/bom-items/{item['id']}",
                                json=patch | {"quantity": "0.123456"}, headers=admin_headers)
    assert response.status_code == 200, response.text
    assert app_client.get(items_url).json()[0]["quantity"] == "0.123456"
    response = app_client.patch(f"/database/bom-items/{item['id']}",
                                json=patch | {"component_version_id": c["id"]}, headers=admin_headers)
    assert response.status_code == 200, response.text
    assert app_client.get(items_url).json()[0]["component_version_id"] == c["id"]
    response = app_client.request("DELETE", f"/database/bom-items/{item['id']}",
                                  json={"reason": "Удаление"}, headers=admin_headers)
    assert response.status_code == 200, response.text
    assert app_client.get(items_url).json() == []
    history = app_client.get(history_url).json()
    assert [change["operations"][0]["operation"] for change in history] == [
        "add", "change_quantity", "replace", "remove",
    ]
    assert history[1]["operations"][0]["before"]["component_version_id"] == b["id"]
    assert history[1]["operations"][0]["after"]["quantity"] == "0.123456"
    assert all(change["reason"] and change["created_at"] and change["product_version_id"] == a["id"] for change in history)
    assert app_client.get(f"/database/products/{products[0]['id']}/versions").json() == [a]
    assert app_client.get(f"/database/product-versions/{a['id']}").json() == a


def test_bom_roles_and_missing_resources(app_client, admin_headers, user_headers, catalog):
    products, (a, b, _), unit = catalog
    payload = item_payload(a, b, unit)
    mutations = [("POST", "/database/product-versions", {"product_id": products[0]["id"], "reason": "Новая версия"}),
                 ("POST", "/database/bom-items", payload),
                 ("PATCH", "/database/bom-items/99999", {k: v for k, v in payload.items() if k != "parent_version_id"}),
                 ("DELETE", "/database/bom-items/99999", {"reason": "Удаление"})]
    for method, url, body in mutations:
        for headers, expected in [({}, 401), (user_headers, 403)]:
            response = app_client.request(method, url, json=body, headers=headers)
            assert response.status_code == expected, response.text
    assert app_client.get(f"/database/product-versions/{a['id']}/items").json() == []
    assert app_client.get(f"/database/product-versions/{a['id']}/changes").json() == []
    assert len(app_client.get(f"/database/products/{products[0]['id']}/versions").json()) == 1
    for url in ["/database/product-versions/99999", "/database/product-versions/99999/items",
                "/database/product-versions/99999/changes", "/database/products/99999/versions"]:
        assert app_client.get(url).status_code == 404
    for method, url, body in mutations[2:]:
        assert app_client.request(method, url, json=body, headers=admin_headers).status_code == 404


def test_bom_rejects_cycles_duplicates_and_preserves_history(app_client, admin_headers, catalog):
    _, (a, b, c), unit = catalog
    for parent, component in [(a, b), (b, c)]:
        response = app_client.post("/database/bom-items", json=item_payload(parent, component, unit), headers=admin_headers)
        assert response.status_code == 201, response.text
    for parent, component in [(c, a), (c, c), (a, b)]:
        items_url = f"/database/product-versions/{parent['id']}/items"
        changes_url = f"/database/product-versions/{parent['id']}/changes"
        before = app_client.get(items_url).json(), app_client.get(changes_url).json()
        response = app_client.post("/database/bom-items", json=item_payload(parent, component, unit, position=10), headers=admin_headers)
        assert response.status_code == 400, response.text
        assert (app_client.get(items_url).json(), app_client.get(changes_url).json()) == before


def test_version_batch_is_atomic_and_records_initial_items(app_client, admin_headers, catalog):
    products, (a, b, c), unit = catalog
    versions_url = f"/database/products/{products[0]['id']}/versions"
    item = item_payload(a, b, unit)
    item = {key: value for key, value in item.items() if key not in {"parent_version_id", "reason"}}
    initial = app_client.get(versions_url).json()
    body = dict(product_id=products[0]["id"], reason="Начальный состав", items=[item, item | {
        "component_version_id": c["id"], "unit_id": 99999, "position": 10,
    }])
    response = app_client.post("/database/product-versions", json=body, headers=admin_headers)
    assert response.status_code == 404, response.text
    assert app_client.get(versions_url).json() == initial
    body["items"][1]["unit_id"] = unit["id"]
    response = app_client.post("/database/product-versions", json=body, headers=admin_headers)
    assert response.status_code == 201, response.text
    version = response.json()
    assert version["version_number"] == 2 and version["status"] == "draft"
    assert len(app_client.get(f"/database/product-versions/{version['id']}/items").json()) == 2
    history = app_client.get(f"/database/product-versions/{version['id']}/changes").json()
    assert len(history) == 1 and len(history[0]["operations"]) == 2
    # Ошибка commit: история уже вставлена, но вместе с версией и составом откатывается.
    base_item = item | {"component_version_id": a["id"]}
    response = app_client.post("/database/product-versions", headers=admin_headers,
                               json=dict(product_id=products[1]["id"], reason="Состав B2", items=[base_item]))
    assert response.status_code == 201, response.text
    body["items"][0]["component_version_id"] = response.json()["id"]
    before = app_client.get(versions_url).json()
    response = app_client.post("/database/product-versions", json=body, headers=admin_headers)
    assert response.status_code == 400, response.text
    assert app_client.get(versions_url).json() == before


def test_parallel_version_numbers_and_cycle_writes(app_client, admin_headers, catalog):
    products, (a, b, _), unit = catalog
    barrier = Barrier(2)

    def create_version():
        barrier.wait(timeout=5)
        return app_client.post("/database/product-versions", headers=admin_headers,
                               json={"product_id": products[0]["id"], "reason": "Параллельное создание"})
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: create_version(), range(2)))
    assert all(response.status_code == 201 for response in responses), [r.text for r in responses]
    assert sorted(response.json()["version_number"] for response in responses) == [2, 3]
    barrier = Barrier(2)

    def add_edge(edge):
        barrier.wait(timeout=5)
        return app_client.post("/database/bom-items", headers=admin_headers,
                               json=item_payload(*edge, unit))
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(add_edge, [(a, b), (b, a)]))
    assert sorted(response.status_code for response in responses) in ([201, 400], [201, 409])
    assert sum(len(app_client.get(f"/database/product-versions/{v['id']}/items").json()) for v in (a, b)) == 1
    assert sum(len(app_client.get(f"/database/product-versions/{v['id']}/changes").json()) for v in (a, b)) == 1


def test_failed_patch_and_invalid_batches_leave_no_partial_changes(app_client, admin_headers, catalog):
    products, (a, b, c), unit = catalog
    payload = item_payload(a, b, unit)
    response = app_client.post("/database/bom-items", json=payload, headers=admin_headers)
    assert response.status_code == 201, response.text
    item = response.json()
    prefix = f"/database/product-versions/{a['id']}"
    before = app_client.get(prefix + "/items").json(), app_client.get(prefix + "/changes").json()
    patch = {key: value for key, value in payload.items() if key != "parent_version_id"}
    for bad_fields, expected in [({"unit_id": 99999}, 404), ({"component_version_id": 99999}, 404),
                                 ({"component_version_id": a["id"]}, 400), ({"reason": "  "}, 422),
                                 ({"for_quantity": "0"}, 422)]:
        response = app_client.patch(f"/database/bom-items/{item['id']}",
                                    json=patch | bad_fields, headers=admin_headers)
        assert response.status_code == expected, response.text
        assert (app_client.get(prefix + "/items").json(), app_client.get(prefix + "/changes").json()) == before
    snapshot = {key: value for key, value in patch.items() if key != "reason"}
    versions_url = f"/database/products/{products[0]['id']}/versions"
    before_versions = app_client.get(versions_url).json()
    for other in [snapshot | {"position": 10}, snapshot | {"component_version_id": c["id"]}]:
        response = app_client.post("/database/product-versions", headers=admin_headers,
                                   json=dict(product_id=products[0]["id"], reason="Дубликат", items=[snapshot, other]))
        assert response.status_code == 422, response.text
        assert app_client.get(versions_url).json() == before_versions
