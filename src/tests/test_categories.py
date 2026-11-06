from typing import Any

import pytest
from fastapi.testclient import TestClient


def test_create_get_and_tree_nested_categories(
    app_client: TestClient,
    api,
    root_category: dict[str, Any],
) -> None:
    parent = api.create_category("Процессоры")
    child = api.create_category("AMD", parent["id"])

    assert parent["parent_id"] == root_category["id"]
    assert child["parent_id"] == parent["id"]

    get_response = app_client.get(f"/database/categories/{child['id']}")
    assert get_response.status_code == 200, get_response.text
    assert get_response.json() == child

    list_response = app_client.get("/database/categories")
    assert list_response.status_code == 200, list_response.text
    assert {item["id"] for item in list_response.json()} == {
        root_category["id"],
        parent["id"],
        child["id"],
    }

    tree_response = app_client.get("/database/tree")
    assert tree_response.status_code == 200, tree_response.text
    tree = tree_response.json()
    parent_node = next(item for item in tree["children"] if item["id"] == parent["id"])
    assert [item["id"] for item in parent_node["children"]] == [child["id"]]
    assert parent_node["products"] == []


def test_update_move_and_delete_category(
    app_client: TestClient,
    admin_headers: dict[str, str],
    api,
) -> None:
    source = api.create_category("Исходная")
    target = api.create_category("Целевая")
    category = api.create_category("Видеокарты", source["id"])

    update_response = app_client.patch(
        f"/database/categories/{category['id']}",
        json={"name": "Графические ускорители"},
        headers=admin_headers,
    )
    assert update_response.status_code == 200, update_response.text
    assert update_response.json()["name"] == "Графические ускорители"

    move_response = app_client.patch(
        f"/database/categories/{category['id']}/move",
        json={"new_parent_id": target["id"]},
        headers=admin_headers,
    )
    assert move_response.status_code == 200, move_response.text
    assert move_response.json()["parent_id"] == target["id"]

    delete_response = app_client.delete(
        f"/database/categories/{category['id']}",
        headers=admin_headers,
    )
    assert delete_response.status_code == 200, delete_response.text

    get_response = app_client.get(f"/database/categories/{category['id']}")
    assert get_response.status_code == 404, get_response.text


def test_category_names_are_unique_only_within_parent(api) -> None:
    first_parent = api.create_category("Первый родитель")
    second_parent = api.create_category("Второй родитель")
    category = api.create_category("Память", first_parent["id"])

    duplicate_response = api.client.post(
        "/database/categories",
        json={"name": category["name"], "code": "DUPLICATE", "parent_id": first_parent["id"]},
        headers=api.headers,
    )
    assert duplicate_response.status_code == 400, duplicate_response.text

    same_name_elsewhere = api.create_category(category["name"], second_parent["id"])
    assert same_name_elsewhere["parent_id"] == second_parent["id"]


def test_category_cannot_be_moved_into_itself_or_descendant(
    app_client: TestClient,
    admin_headers: dict[str, str],
    api,
    root_category: dict[str, Any],
) -> None:
    parent = api.create_category("Родитель")
    child = api.create_category("Потомок", parent["id"])

    for new_parent_id in [parent["id"], child["id"]]:
        response = app_client.patch(
            f"/database/categories/{parent['id']}/move",
            json={"new_parent_id": new_parent_id},
            headers=admin_headers,
        )
        assert response.status_code == 400, response.text

    get_response = app_client.get(f"/database/categories/{parent['id']}")
    assert get_response.status_code == 200, get_response.text
    assert get_response.json()["parent_id"] == root_category["id"]


def test_root_category_cannot_be_renamed_moved_or_deleted(
    app_client: TestClient,
    admin_headers: dict[str, str],
    root_category: dict[str, Any],
) -> None:
    root_id = root_category["id"]
    rename_response = app_client.patch(
        f"/database/categories/{root_id}",
        json={"name": "Новый корень"},
        headers=admin_headers,
    )
    move_response = app_client.patch(
        f"/database/categories/{root_id}/move",
        json={"new_parent_id": root_id},
        headers=admin_headers,
    )
    delete_response = app_client.delete(
        f"/database/categories/{root_id}",
        headers=admin_headers,
    )

    assert rename_response.status_code == 400, rename_response.text
    assert move_response.status_code == 400, move_response.text
    assert delete_response.status_code == 400, delete_response.text
    assert delete_response.json()["detail"] == "Нельзя удалить корневую вершину"

    get_response = app_client.get(f"/database/categories/{root_id}")
    assert get_response.status_code == 200, get_response.text
    assert get_response.json() == {
        "id": root_id,
        "name": "Комплектующие ПК и серверов",
        "parent_id": None,
        "code": "ROOT",
        "sort_order": 0,
        "quantity_unit_id": None,
    }


def test_non_empty_category_cannot_be_deleted(
    app_client: TestClient,
    admin_headers: dict[str, str],
    api,
) -> None:
    parent = api.create_category("Родитель с потомком")
    api.create_category("Дочерняя", parent["id"])

    child_response = app_client.delete(
        f"/database/categories/{parent['id']}",
        headers=admin_headers,
    )
    assert child_response.status_code == 400, child_response.text

    with_product = api.create_category("Категория с товаром")
    api.create_product(with_product["id"], "Товар")

    product_response = app_client.delete(
        f"/database/categories/{with_product['id']}",
        headers=admin_headers,
    )
    assert product_response.status_code == 400, product_response.text

    categories_response = app_client.get("/database/categories")
    assert categories_response.status_code == 200, categories_response.text
    assert {parent["id"], with_product["id"]}.issubset(
        {item["id"] for item in categories_response.json()}
    )


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("GET", "/database/categories/999999", None),
        ("PATCH", "/database/categories/999999", {"name": "Отсутствует"}),
        (
            "PATCH",
            "/database/categories/999999/move",
            {"new_parent_id": 1},
        ),
        ("DELETE", "/database/categories/999999", None),
    ],
)
def test_missing_category_returns_404(
    app_client: TestClient,
    admin_headers: dict[str, str],
    method: str,
    path: str,
    payload: dict[str, Any] | None,
) -> None:
    response = app_client.request(
        method,
        path,
        json=payload,
        headers=admin_headers,
    )

    assert response.status_code == 404, response.text
    assert "не найден" in response.json()["detail"].lower()


def test_category_metadata_ordering_and_partial_updates(api, root_category):
    unit = api.create_unit("Штука", "шт")
    later = api.create_category("Альфа", code="CPU", sort_order=20, quantity_unit_id=unit["id"])
    earlier = api.create_category("Ядра", code="CORES", sort_order=10)
    response = api.client.get("/database/categories")
    siblings = [item for item in response.json() if item["parent_id"] == root_category["id"]]
    assert [item["id"] for item in siblings] == [earlier["id"], later["id"]]
    tree = api.client.get("/database/tree").json()
    assert [item["id"] for item in tree["children"]] == [earlier["id"], later["id"]]
    assert tree["children"][1]["quantity_unit_id"] == unit["id"]

    renamed = api.client.patch(f"/database/categories/{later['id']}", json={"name": "Процессоры"}, headers=api.headers)
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["code"] == "CPU"
    assert renamed.json()["quantity_unit_id"] == unit["id"]
    reordered = api.client.patch(f"/database/categories/{later['id']}", json={"sort_order": 0}, headers=api.headers)
    assert reordered.status_code == 200, reordered.text
    assert api.client.get("/database/tree").json()["children"][0]["id"] == later["id"]

    used = api.client.delete(f"/database/measurement-units/{unit['id']}", headers=api.headers)
    assert used.status_code == 400, used.text
    cleared = api.client.patch(f"/database/categories/{later['id']}", json={"quantity_unit_id": None}, headers=api.headers)
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["quantity_unit_id"] is None
    assert api.client.delete(f"/database/measurement-units/{unit['id']}", headers=api.headers).status_code == 200


def test_category_codes_are_global_case_insensitive_and_root_is_protected(api, root_category):
    parent = api.create_category("Процессоры", code="CPU")
    child = api.create_category("Серверные", parent["id"], code="SERVER")
    duplicate = api.client.post("/database/categories", json={"name": "Другая", "parent_id": parent["id"], "code": " cpu "}, headers=api.headers)
    assert duplicate.status_code == 400, duplicate.text
    duplicate_update = api.client.patch(f"/database/categories/{child['id']}", json={"code": "cpu"}, headers=api.headers)
    assert duplicate_update.status_code == 400, duplicate_update.text
    assert api.client.get(f"/database/categories/{child['id']}").json()["code"] == "SERVER"
    root_update = api.client.patch(f"/database/categories/{root_category['id']}", json={"code": "OTHER"}, headers=api.headers)
    assert root_update.status_code == 400, root_update.text
    unit = api.create_unit("Штука", "шт")
    root_unit = api.client.patch(f"/database/categories/{root_category['id']}", json={"quantity_unit_id": unit["id"]}, headers=api.headers)
    assert root_unit.status_code == 200, root_unit.text


@pytest.mark.parametrize("changes", [{"code": " "}, {"code": None}, {"name": None}, {"sort_order": -1}, {"sort_order": None}, {}])
def test_category_metadata_rejects_invalid_patch(api, changes):
    category = api.create_category("Процессоры")
    response = api.client.patch(f"/database/categories/{category['id']}", json=changes, headers=api.headers)
    assert response.status_code == 422, response.text
    assert api.client.get(f"/database/categories/{category['id']}").json() == category


def test_category_quantity_unit_must_exist(api):
    response = api.client.post("/database/categories", json={"code": "CPU", "name": "Процессоры", "quantity_unit_id": 999999}, headers=api.headers)
    assert response.status_code == 404, response.text
