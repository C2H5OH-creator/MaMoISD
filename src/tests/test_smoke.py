from typing import Any

from fastapi.testclient import TestClient


def test_ping_returns_exact_response(app_client: TestClient) -> None:
    response = app_client.get("/info/ping")

    assert response.status_code == 200, response.text
    assert response.json() == {"status": "pong"}


def test_product_page_is_available_by_direct_link(app_client: TestClient) -> None:
    response = app_client.get("/products/123")

    assert response.status_code == 200
    assert 'id="productPage"' in response.text
    assert "/products/{product_id}" not in app_client.get("/openapi.json").json()["paths"]


def test_tree_contains_single_root(
    app_client: TestClient,
    root_category: dict[str, Any],
) -> None:
    assert root_category["name"] == "Комплектующие ПК и серверов"
    assert root_category["type"] == "category"
    assert root_category["parent_id"] is None
    assert root_category["children"] == []
    assert root_category["products"] == []

    response = app_client.get("/database/categories")
    assert response.status_code == 200, response.text
    roots = [item for item in response.json() if item["parent_id"] is None]
    assert [item["id"] for item in roots] == [root_category["id"]]


def test_database_info_reports_empty_test_database(
    app_client: TestClient,
    root_category: dict[str, Any],
) -> None:
    response = app_client.get("/database/info")

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"].endswith("_test")
    assert payload["root_category_id"] == root_category["id"]
    assert payload["categories_count"] == 1
    assert payload["products_count"] == 0
    assert payload["parameter_values_count"] == 0


def test_repeated_migration_preserves_data(
    app_client: TestClient,
    admin_headers: dict[str, str],
    api,
    root_category: dict[str, Any],
) -> None:
    from alembic import command

    from src.db.migrations import get_alembic_config

    category = api.create_category("Процессоры")

    command.upgrade(get_alembic_config(), "head")

    category_response = app_client.get(f"/database/categories/{category['id']}")
    assert category_response.status_code == 200, category_response.text
    assert category_response.json() == category

    categories_response = app_client.get("/database/categories")
    assert categories_response.status_code == 200, categories_response.text
    categories = categories_response.json()
    assert len(categories) == 2
    roots = [item for item in categories if item["parent_id"] is None]
    assert [item["id"] for item in roots] == [root_category["id"]]


def test_schema_creation_endpoint_is_removed(
    app_client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    response = app_client.post("/database/tables/create", headers=admin_headers)
    assert response.status_code == 404, response.text
    assert "/database/tables/create" not in app_client.get("/openapi.json").json()["paths"]
