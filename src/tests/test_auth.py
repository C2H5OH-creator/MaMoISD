from typing import Any

import pytest
from fastapi.testclient import TestClient


def test_admin_login_returns_token_and_role(
    app_client: TestClient,
    admin_credentials: dict[str, str],
) -> None:
    response = app_client.post("/auth/login", json=admin_credentials)

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["token_type"] == "bearer"
    assert payload["username"] == "test_admin"
    assert payload["role"] == "admin"
    assert payload["expires_in"] == 3600
    assert isinstance(payload["access_token"], str)
    assert payload["access_token"].count(".") == 1


@pytest.mark.parametrize(
    "credentials",
    [
        {"username": "test_admin", "password": "wrong"},
        {"username": "missing_user", "password": "wrong"},
    ],
)
def test_login_rejects_invalid_credentials(
    app_client: TestClient,
    credentials: dict[str, str],
) -> None:
    response = app_client.post("/auth/login", json=credentials)

    assert response.status_code == 401, response.text
    assert response.json()["detail"] == "Неверный логин или пароль"


def test_auth_me_returns_current_user(
    app_client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    response = app_client.get("/auth/me", headers=admin_headers)

    assert response.status_code == 200, response.text
    assert response.json() == {"username": "test_admin", "role": "admin"}


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer invalid-token"},
        {"Authorization": "Basic invalid-token"},
    ],
)
def test_auth_me_requires_valid_bearer_token(
    app_client: TestClient,
    headers: dict[str, str],
) -> None:
    response = app_client.get("/auth/me", headers=headers)

    assert response.status_code == 401, response.text


def test_public_reads_and_search_do_not_require_token(
    app_client: TestClient,
    root_category: dict[str, Any],
) -> None:
    categories_response = app_client.get("/database/categories")
    tree_response = app_client.get("/database/tree")
    search_response = app_client.post(
        f"/database/categories/{root_category['id']}/products/search",
        json={"filters": []},
    )

    assert categories_response.status_code == 200, categories_response.text
    assert tree_response.status_code == 200, tree_response.text
    assert search_response.status_code == 200, search_response.text
    assert search_response.json() == {"items": [], "total": 0, "limit": 24, "offset": 0}


def test_write_requires_admin_and_failed_writes_have_no_side_effects(
    app_client: TestClient,
    admin_headers: dict[str, str],
    user_headers: dict[str, str],
    root_category: dict[str, Any],
) -> None:
    payload = {"name": "Серверные комплектующие", "code": "SERVER"}

    anonymous_response = app_client.post("/database/categories", json=payload)
    user_response = app_client.post(
        "/database/categories",
        json=payload,
        headers=user_headers,
    )

    assert anonymous_response.status_code == 401, anonymous_response.text
    assert anonymous_response.json()["detail"] == "Требуется авторизация"
    assert user_response.status_code == 403, user_response.text
    assert user_response.json()["detail"] == "Для операции нужны права администратора"

    before_create = app_client.get("/database/categories")
    assert before_create.status_code == 200, before_create.text
    assert [item["id"] for item in before_create.json()] == [root_category["id"]]

    admin_response = app_client.post(
        "/database/categories",
        json=payload,
        headers=admin_headers,
    )
    assert admin_response.status_code == 201, admin_response.text
    assert admin_response.json()["parent_id"] == root_category["id"]
