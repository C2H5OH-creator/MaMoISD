import asyncio
import os
from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import asyncpg
import pytest
from fastapi.testclient import TestClient

TEST_DATABASE = os.getenv("TEST_POSTGRES_DB", "mispris_test")
if not TEST_DATABASE.endswith("_test"):
    raise RuntimeError("TEST_POSTGRES_DB должен оканчиваться на _test")

os.environ["POSTGRES_DB"] = TEST_DATABASE
os.environ.update(
    {
        "ADMIN_USERNAME": "test_admin",
        "ADMIN_PASSWORD": "test_admin_password",
        "USER_USERNAME": "test_user",
        "USER_PASSWORD": "test_user_password",
        "AUTH_SECRET": "test_only_auth_secret",
        "AUTH_TOKEN_TTL_SECONDS": "3600",
    }
)

ADMIN_CREDENTIALS = {
    "username": "test_admin",
    "password": "test_admin_password",
}
USER_CREDENTIALS = {
    "username": "test_user",
    "password": "test_user_password",
}


async def _truncate_database() -> None:
    from src.db.database import get_postgres_creds

    creds = get_postgres_creds()
    database = creds["database"]
    if database != TEST_DATABASE or not database.endswith("_test"):
        raise RuntimeError("Очистка разрешена только в предназначенной тестовой БД")

    connection = await asyncpg.connect(
        user=creds["user"],
        password=creds["password"],
        host=creds["host"],
        port=int(creds["port"]),
        database=database,
    )
    try:
        await connection.execute(
            """
            TRUNCATE TABLE
                orders,
                operation_resources,
                operation_inputs,
                route_operations,
                typical_process_resources,
                typical_process_operations,
                typical_processes,
                profession_rates,
                professions,
                grcs,
                departments,
                operation_classes,
                configuration_variants,
                configuration_templates,
                specification_changes,
                bom_items,
                product_versions,
                product_parameter_values,
                category_parameters,
                products,
                parameters,
                measurement_units,
                enumeration_values,
                enumerations,
                categories
            RESTART IDENTITY CASCADE
            """
        )
        await connection.execute(
            "INSERT INTO categories (name, parent_id, code) VALUES ($1, NULL, 'ROOT')",
            "Комплектующие ПК и серверов",
        )
    finally:
        await connection.close()


def _login_headers(client: TestClient, credentials: dict[str, str]) -> dict[str, str]:
    response = client.post("/auth/login", json=credentials)
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def migrated_database() -> None:
    from alembic import command

    from src.db.migrations import get_alembic_config

    command.upgrade(get_alembic_config(), "head")


@pytest.fixture(scope="session")
def app_client(migrated_database: None) -> Iterator[TestClient]:
    from src.main import app

    with TestClient(app) as client:
        yield client


@pytest.fixture(scope="session")
def admin_credentials() -> dict[str, str]:
    return ADMIN_CREDENTIALS.copy()


@pytest.fixture(scope="session")
def user_credentials() -> dict[str, str]:
    return USER_CREDENTIALS.copy()


@pytest.fixture(scope="session")
def admin_headers(app_client: TestClient) -> dict[str, str]:
    return _login_headers(app_client, ADMIN_CREDENTIALS)


@pytest.fixture(scope="session")
def user_headers(app_client: TestClient) -> dict[str, str]:
    return _login_headers(app_client, USER_CREDENTIALS)


@pytest.fixture(autouse=True)
def clean_database(
    app_client: TestClient,
) -> Iterator[None]:
    asyncio.run(_truncate_database())
    yield


@pytest.fixture
def root_category(app_client: TestClient, clean_database: None) -> dict[str, Any]:
    response = app_client.get("/database/tree")
    assert response.status_code == 200, response.text
    return response.json()


class ApiActions:
    def __init__(self, client: TestClient, headers: dict[str, str]) -> None:
        self.client = client
        self.headers = headers

    @staticmethod
    def _expect(response, status_code: int) -> dict[str, Any]:
        assert response.status_code == status_code, response.text
        return response.json()

    def create_category(
        self,
        name: str,
        parent_id: int | None = None,
        *, code: str | None = None, sort_order: int = 0, quantity_unit_id: int | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "name": name, "code": code or f"CAT-{uuid4().hex[:12]}",
            "sort_order": sort_order, "quantity_unit_id": quantity_unit_id,
        }
        if parent_id is not None:
            payload["parent_id"] = parent_id
        response = self.client.post(
            "/database/categories",
            json=payload,
            headers=self.headers,
        )
        return self._expect(response, 201)

    def create_product(
        self,
        category_id: int,
        name: str,
        *,
        price: float | str = 1000.0,
        quantity: int = 1,
        description: str | None = None,
        parameter_values: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        response = self.client.post(
            "/database/products",
            json={
                "category_id": category_id,
                "name": name,
                "price": price,
                "quantity": quantity,
                "description": description,
                "parameter_values": parameter_values or [],
            },
            headers=self.headers,
        )
        return self._expect(response, 201)

    def create_unit(
        self,
        full_name: str = "Ватты",
        short_name: str = "Вт",
    ) -> dict[str, Any]:
        response = self.client.post(
            "/database/measurement-units",
            json={"full_name": full_name, "short_name": short_name},
            headers=self.headers,
        )
        return self._expect(response, 201)

    def create_enumeration(
        self,
        name: str,
        description: str | None = None,
    ) -> dict[str, Any]:
        response = self.client.post(
            "/database/enumerations",
            json={"name": name, "description": description},
            headers=self.headers,
        )
        return self._expect(response, 201)

    def create_enumeration_value(
        self,
        enum_id: int,
        *,
        value: str | None = None,
        child_enum_id: int | None = None,
        priority: int = 0,
    ) -> dict[str, Any]:
        item_type = "enum" if child_enum_id is not None else "value"
        response = self.client.post(
            f"/database/enumerations/{enum_id}/values",
            json={
                "item_type": item_type,
                "value": value,
                "child_enum_id": child_enum_id,
                "priority": priority,
            },
            headers=self.headers,
        )
        return self._expect(response, 201)

    def create_parameter(
        self,
        code: str,
        *,
        name: str | None = None,
        parameter_type: str = "string",
        unit_id: int | None = None,
        enum_id: int | None = None,
    ) -> dict[str, Any]:
        response = self.client.post(
            "/database/parameters",
            json={
                "code": code,
                "name": name or code,
                "parameter_type": parameter_type,
                "unit_id": unit_id,
                "enum_id": enum_id,
            },
            headers=self.headers,
        )
        return self._expect(response, 201)

    def assign_parameter(
        self,
        category_id: int,
        parameter_id: int,
        *,
        priority: int = 0,
        is_required: bool = False,
        min_value: float | str | None = None,
        max_value: float | str | None = None,
    ) -> dict[str, Any]:
        response = self.client.post(
            f"/database/categories/{category_id}/parameters",
            json={
                "parameter_id": parameter_id,
                "priority": priority,
                "is_required": is_required,
                "min_value": min_value,
                "max_value": max_value,
            },
            headers=self.headers,
        )
        return self._expect(response, 201)

    def set_parameter_value(
        self,
        product_id: int,
        parameter_id: int,
        value: dict[str, Any],
    ) -> dict[str, Any]:
        response = self.client.put(
            f"/database/products/{product_id}/parameters/{parameter_id}",
            json=value,
            headers=self.headers,
        )
        return self._expect(response, 200)


@pytest.fixture
def api(
    app_client: TestClient,
    admin_headers: dict[str, str],
    clean_database: None,
) -> ApiActions:
    return ApiActions(app_client, admin_headers)


@pytest.fixture
def migration_database():
    from src.db.engine import build_database_url, get_postgres_creds
    from src.db.migrations import get_alembic_config
    from src.tests.db_support import _connect

    database = f"mispris_migration_{uuid4().hex}_test"
    assert get_postgres_creds()["database"].endswith("_test")

    async def manage(create):
        assert database.startswith("mispris_migration_") and database.endswith("_test")
        connection = await _connect(get_postgres_creds()["database"])
        try:
            if create:
                await connection.execute(f'CREATE DATABASE "{database}"')
            else:
                await connection.execute(f'DROP DATABASE "{database}"')
        finally:
            await connection.close()

    asyncio.run(manage(True))
    config = get_alembic_config()
    config.attributes["database_url"] = build_database_url(database)
    try:
        yield database, config
    finally:
        asyncio.run(manage(False))
