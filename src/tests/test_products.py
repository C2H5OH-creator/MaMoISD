from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient


def test_product_crud_with_parameter_values_and_move(
    app_client: TestClient,
    admin_headers: dict[str, str],
    api,
) -> None:
    source = api.create_category("Исходная категория")
    target = api.create_category("Целевая категория")
    parameter = api.create_parameter("socket", name="Socket")
    api.assign_parameter(source["id"], parameter["id"])
    api.assign_parameter(target["id"], parameter["id"])
    product = api.create_product(
        source["id"],
        "AMD Ryzen 7",
        price=14990.0,
        quantity=7,
        description="8 ядер",
        parameter_values=[{"parameter_id": parameter["id"], "val_str": "AM5"}],
    )

    assert product["category_id"] == source["id"]
    assert Decimal(product["price"]) == Decimal("14990.0")
    assert product["quantity"] == 7
    assert "specifications" not in product
    assert product["parameter_values"][0]["parameter"]["name"] == "Socket"
    assert product["parameter_values"][0]["val_str"] == "AM5"

    get_response = app_client.get(f"/database/products/{product['id']}")
    assert get_response.status_code == 200, get_response.text
    assert get_response.json() == product

    value_id = product["parameter_values"][0]["id"]
    update_response = app_client.patch(
        f"/database/products/{product['id']}",
        json={
            "name": "AMD Ryzen 7 7700",
            "price": 18990.0,
            "quantity": 4,
            "description": None,
            "parameter_values": [{"parameter_id": parameter["id"], "val_str": "AM5"}],
        },
        headers=admin_headers,
    )
    assert update_response.status_code == 200, update_response.text
    assert update_response.json()["name"] == "AMD Ryzen 7 7700"
    assert update_response.json()["parameter_values"][0]["id"] == value_id

    move_response = app_client.patch(
        f"/database/products/{product['id']}/move",
        json={"new_category_id": target["id"]},
        headers=admin_headers,
    )
    assert move_response.status_code == 200, move_response.text
    assert move_response.json()["category_id"] == target["id"]
    assert move_response.json()["parameter_values"][0]["id"] == value_id

    delete_response = app_client.delete(
        f"/database/products/{product['id']}",
        headers=admin_headers,
    )
    assert delete_response.status_code == 200, delete_response.text
    missing_response = app_client.get(f"/database/products/{product['id']}")
    assert missing_response.status_code == 404, missing_response.text


@pytest.mark.parametrize(
    "invalid_fields",
    [
        {"price": -0.01},
        {"quantity": -1},
    ],
)
def test_product_rejects_negative_price_and_quantity(
    app_client: TestClient,
    api,
    invalid_fields: dict[str, Any],
) -> None:
    category = api.create_category("Процессоры")
    payload = {
        "category_id": category["id"],
        "name": "Некорректный товар",
        "price": 100.0,
        "quantity": 1,
        "parameter_values": [],
        **invalid_fields,
    }

    response = app_client.post(
        "/database/products",
        json=payload,
        headers=api.headers,
    )

    assert response.status_code == 422, response.text
    products_response = app_client.get("/database/products")
    assert products_response.status_code == 200, products_response.text
    assert products_response.json() == {"items": [], "total": 0, "limit": 24, "offset": 0}


def test_product_real_parameter_uses_shared_unit_and_exact_decimal(api) -> None:
    category = api.create_category("Процессоры")
    unit = api.create_unit("Ватты", "Вт")
    parameter = api.create_parameter(
        "tdp",
        name="TDP",
        parameter_type="real",
        unit_id=unit["id"],
    )
    api.assign_parameter(category["id"], parameter["id"])

    product = api.create_product(
        category["id"],
        "Процессор",
        parameter_values=[{"parameter_id": parameter["id"], "val_real": "65.000001"}],
    )

    value = product["parameter_values"][0]
    assert value["parameter"]["unit_id"] == unit["id"]
    assert value["val_real"] == "65.000001"


def test_product_parameter_can_use_enumeration_value(api) -> None:
    category = api.create_category("Материнские платы")
    enumeration = api.create_enumeration("Форм-факторы")
    enum_value = api.create_enumeration_value(enumeration["id"], value="ATX")
    parameter = api.create_parameter(
        "form_factor",
        parameter_type="enum",
        enum_id=enumeration["id"],
    )
    api.assign_parameter(category["id"], parameter["id"])

    product = api.create_product(
        category["id"],
        "Материнская плата",
        parameter_values=[{"parameter_id": parameter["id"], "enum_value_id": enum_value["id"]}],
    )

    value = product["parameter_values"][0]
    assert value["val_str"] is None
    assert value["enum_value_id"] == enum_value["id"]
    assert value["parameter"]["enum_id"] == enumeration["id"]


def test_products_share_parameter_definition_and_legacy_endpoint_is_removed(api) -> None:
    category = api.create_category("Процессоры")
    parameter = api.create_parameter("socket", name="Сокет")
    api.assign_parameter(category["id"], parameter["id"])

    first = api.create_product(
        category["id"],
        "Первый процессор",
        parameter_values=[{"parameter_id": parameter["id"], "val_str": "AM5"}],
    )
    second = api.create_product(
        category["id"],
        "Второй процессор",
        parameter_values=[{"parameter_id": parameter["id"], "val_str": "AM5"}],
    )

    assert first["parameter_values"][0]["parameter_id"] == parameter["id"]
    assert second["parameter_values"][0]["parameter_id"] == parameter["id"]
    assert first["parameter_values"][0]["id"] != second["parameter_values"][0]["id"]
    assert api.client.get("/database/specifications").status_code == 404
    assert "/database/specifications" not in api.client.get("/openapi.json").json()["paths"]


@pytest.mark.parametrize(
    "value",
    [
        {"parameter_id": 1},
        {"parameter_id": 1, "val_str": "AM5", "val_int": 8},
        {"val_str": "AM5"},
    ],
)
def test_invalid_parameter_value_payload_returns_422_without_product(api, value) -> None:
    category = api.create_category("Процессоры")
    response = api.client.post(
        "/database/products",
        json={
            "category_id": category["id"],
            "name": "Некорректный товар",
            "price": 100.0,
            "quantity": 1,
            "parameter_values": [value],
        },
        headers=api.headers,
    )

    assert response.status_code == 422, response.text
    assert api.client.get("/database/products").json() == {"items": [], "total": 0, "limit": 24, "offset": 0}


def test_duplicate_parameter_values_return_422_without_product(api) -> None:
    category = api.create_category("Процессоры")
    response = api.client.post(
        "/database/products",
        json={
            "category_id": category["id"],
            "name": "Некорректный товар",
            "price": 100.0,
            "quantity": 1,
            "parameter_values": [
                {"parameter_id": 1, "val_str": "AM5"},
                {"parameter_id": 1, "val_str": "AM4"},
            ],
        },
        headers=api.headers,
    )

    assert response.status_code == 422, response.text
    assert api.client.get("/database/products").json() == {"items": [], "total": 0, "limit": 24, "offset": 0}


def test_missing_parameter_reference_returns_404_without_product(api) -> None:
    category = api.create_category("Процессоры")
    response = api.client.post(
        "/database/products",
        json={
            "category_id": category["id"],
            "name": "Товар со ссылкой",
            "price": 100.0,
            "quantity": 1,
            "parameter_values": [{"parameter_id": 999999, "val_str": "AM5"}],
        },
        headers=api.headers,
    )

    assert response.status_code == 404, response.text
    assert api.client.get("/database/products").json() == {"items": [], "total": 0, "limit": 24, "offset": 0}


def test_invalid_parameter_value_rolls_back_product_creation(api) -> None:
    category = api.create_category("Процессоры")
    parameter = api.create_parameter("cores", parameter_type="integer")
    api.assign_parameter(category["id"], parameter["id"])

    response = api.client.post(
        "/database/products",
        json={
            "category_id": category["id"],
            "name": "Некорректный товар",
            "price": 100.0,
            "quantity": 1,
            "parameter_values": [{"parameter_id": parameter["id"], "val_str": "8"}],
        },
        headers=api.headers,
    )

    assert response.status_code == 400, response.text
    assert api.client.get("/database/products").json() == {"items": [], "total": 0, "limit": 24, "offset": 0}


def test_tree_and_summary_use_parameter_values(api, root_category) -> None:
    category = api.create_category("Процессоры")
    parameter = api.create_parameter("cores", parameter_type="integer")
    api.assign_parameter(category["id"], parameter["id"])
    product = api.create_product(
        category["id"],
        "Процессор",
        parameter_values=[{"parameter_id": parameter["id"], "val_int": 8}],
    )

    tree = api.client.get("/database/tree").json()
    category_node = next(item for item in tree["children"] if item["id"] == category["id"])
    tree_product = category_node["products"][0]
    assert tree_product["id"] == product["id"]
    assert tree_product["parameter_values"][0]["val_int"] == 8
    assert "specifications" not in tree_product

    info = api.client.get("/database/info").json()
    assert info["parameter_values_count"] == 1
    assert "specifications_count" not in info


@pytest.mark.parametrize("method", ["POST", "PATCH"])
def test_legacy_specifications_payload_is_rejected_without_data_loss(app_client, admin_headers, api, method):
    category = api.create_category("Проверка старого формата")
    parameter = api.create_parameter("legacy_guard", name="Цвет")
    api.assign_parameter(category["id"], parameter["id"])
    product = api.create_product(
        category["id"], "Исходный товар",
        parameter_values=[{"parameter_id": parameter["id"], "val_str": "чёрный"}],
    )
    payload = {"name": "Новый товар", "price": "10.00", "quantity": 1,
               "specifications": [{"name": "Цвет", "value": "белый"}]}
    path = "/database/products"
    if method == "POST":
        payload["category_id"] = category["id"]
    else:
        path += f"/{product['id']}"
    response = app_client.request(method, path, json=payload, headers=admin_headers)
    assert response.status_code == 422, response.text
    saved = app_client.get(f"/database/products/{product['id']}").json()
    assert saved["name"] == "Исходный товар"
    assert saved["parameter_values"][0]["val_str"] == "чёрный"


def test_product_kind_roundtrip_and_patch_preserves_kind(app_client, admin_headers, root_category):
    payload = dict(name="Сборка", category_id=root_category["id"], price="10", quantity=1,
                   description=None, product_kind="assembly")
    response = app_client.post("/database/products", json=payload, headers=admin_headers)
    assert response.status_code == 201, response.text
    product = response.json()
    assert product["product_kind"] == "assembly"
    product_id = product["id"]
    update = {key: value for key, value in payload.items() if key not in {"category_id", "product_kind"}}
    response = app_client.patch(f"/database/products/{product_id}", json=update, headers=admin_headers)
    assert response.status_code == 200, response.text
    assert response.json()["product_kind"] == "assembly"
    assert app_client.get(f"/database/products/{product_id}").json()["product_kind"] == "assembly"
    assert app_client.get("/database/products").json()["items"][0]["product_kind"] == "assembly"
    response = app_client.patch(f"/database/products/{product_id}",
                                json=update | {"product_kind": "service"}, headers=admin_headers)
    assert response.status_code == 200, response.text
    assert app_client.get(f"/database/products/{product_id}").json()["product_kind"] == "service"
