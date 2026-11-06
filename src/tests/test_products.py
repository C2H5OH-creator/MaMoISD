from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient


def test_product_crud_and_move(
    app_client: TestClient,
    admin_headers: dict[str, str],
    api,
) -> None:
    source = api.create_category("Исходная категория")
    target = api.create_category("Целевая категория")
    product = api.create_product(
        source["id"],
        "AMD Ryzen 7",
        price=14990.0,
        quantity=7,
        description="8 ядер",
        specifications=[{"name": "Socket", "value": "AM5"}],
    )

    assert product["category_id"] == source["id"]
    assert Decimal(product["price"]) == Decimal("14990.0")
    assert product["quantity"] == 7
    assert product["specifications"][0]["name"] == "Socket"

    get_response = app_client.get(f"/database/products/{product['id']}")
    assert get_response.status_code == 200, get_response.text
    assert get_response.json() == product

    specification_id = product["specifications"][0]["id"]
    update_response = app_client.patch(
        f"/database/products/{product['id']}",
        json={
            "name": "AMD Ryzen 7 7700",
            "price": 18990.0,
            "quantity": 4,
            "description": None,
            "specifications": [{"specification_id": specification_id}],
        },
        headers=admin_headers,
    )
    assert update_response.status_code == 200, update_response.text
    assert update_response.json()["name"] == "AMD Ryzen 7 7700"
    assert update_response.json()["specifications"][0]["id"] == specification_id

    move_response = app_client.patch(
        f"/database/products/{product['id']}/move",
        json={"new_category_id": target["id"]},
        headers=admin_headers,
    )
    assert move_response.status_code == 200, move_response.text
    assert move_response.json()["category_id"] == target["id"]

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
        "specifications": [],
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
    assert products_response.json() == []


def test_product_specifications_with_existing_and_custom_units(api) -> None:
    category = api.create_category("Процессоры")
    unit = api.create_unit("Ватты", "Вт")
    product = api.create_product(
        category["id"],
        "Процессор",
        specifications=[
            {"name": "TDP", "value": "65", "unit_id": unit["id"]},
            {
                "name": "Техпроцесс",
                "value": "5",
                "custom_unit_full_name": "нанометры",
                "custom_unit_short_name": "нм",
            },
        ],
    )

    specifications = {item["name"]: item for item in product["specifications"]}
    assert specifications["TDP"]["unit_id"] == unit["id"]
    assert specifications["TDP"]["custom_unit_full_name"] is None
    assert specifications["Техпроцесс"]["unit_id"] is None
    assert specifications["Техпроцесс"]["custom_unit_full_name"] == "нанометры"
    assert specifications["Техпроцесс"]["custom_unit_short_name"] == "нм"


def test_product_specification_can_use_enumeration_value(api) -> None:
    category = api.create_category("Материнские платы")
    enumeration = api.create_enumeration("Форм-факторы")
    enum_value = api.create_enumeration_value(enumeration["id"], value="ATX")

    product = api.create_product(
        category["id"],
        "Материнская плата",
        specifications=[{"name": "Форм-фактор", "enum_value_id": enum_value["id"]}],
    )

    specification = product["specifications"][0]
    assert specification["value"] is None
    assert specification["enum_value_id"] == enum_value["id"]
    assert specification["unit_id"] is None


def test_specifications_are_canonical_and_reusable_by_id(
    app_client: TestClient,
    api,
) -> None:
    category = api.create_category("Процессоры")
    first = api.create_product(
        category["id"],
        "Первый процессор",
        specifications=[{"name": "Socket", "value": "AM5"}],
    )
    second = api.create_product(
        category["id"],
        "Второй процессор",
        specifications=[{"name": "socket", "value": "AM5"}],
    )

    first_specification = first["specifications"][0]
    second_specification = second["specifications"][0]
    assert second_specification["id"] == first_specification["id"]

    third = api.create_product(
        category["id"],
        "Третий процессор",
        specifications=[{"specification_id": first_specification["id"]}],
    )
    assert third["specifications"] == [first_specification]

    list_response = app_client.get("/database/specifications")
    assert list_response.status_code == 200, list_response.text
    assert list_response.json() == [first_specification]


@pytest.mark.parametrize(
    "specification",
    [
        {"name": "Без значения"},
        {"name": "Два значения", "value": "AM5", "enum_value_id": 1},
        {"specification_id": 1, "name": "Смешанный payload", "value": "AM5"},
        {
            "name": "Две единицы",
            "value": "65",
            "unit_id": 1,
            "custom_unit_full_name": "Ватты",
            "custom_unit_short_name": "Вт",
        },
        {
            "name": "Неполная единица",
            "value": "5",
            "custom_unit_full_name": "нанометры",
        },
        {"name": "Enum с единицей", "enum_value_id": 1, "unit_id": 1},
    ],
)
def test_invalid_specification_payload_returns_422_without_product(
    app_client: TestClient,
    api,
    specification: dict[str, Any],
) -> None:
    category = api.create_category("Процессоры")
    response = app_client.post(
        "/database/products",
        json={
            "category_id": category["id"],
            "name": "Некорректный товар",
            "price": 100.0,
            "quantity": 1,
            "specifications": [specification],
        },
        headers=api.headers,
    )

    assert response.status_code == 422, response.text
    products_response = app_client.get("/database/products")
    assert products_response.status_code == 200, products_response.text
    assert products_response.json() == []


def test_missing_specification_reference_returns_404_without_product(
    app_client: TestClient,
    api,
) -> None:
    category = api.create_category("Процессоры")
    response = app_client.post(
        "/database/products",
        json={
            "category_id": category["id"],
            "name": "Товар со ссылкой",
            "price": 100.0,
            "quantity": 1,
            "specifications": [{"specification_id": 999999}],
        },
        headers=api.headers,
    )

    assert response.status_code == 404, response.text
    products_response = app_client.get("/database/products")
    assert products_response.status_code == 200, products_response.text
    assert products_response.json() == []
