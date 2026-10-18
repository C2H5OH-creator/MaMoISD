from typing import Any

import pytest
from fastapi.testclient import TestClient


def test_enumeration_and_value_crud(
    app_client: TestClient,
    admin_headers: dict[str, str],
    api,
) -> None:
    enumeration = api.create_enumeration("Форм-факторы", "Форматы плат")
    value = api.create_enumeration_value(
        enumeration["id"],
        value="ATX",
        priority=10,
    )

    detail_response = app_client.get(f"/database/enumerations/{enumeration['id']}")
    assert detail_response.status_code == 200, detail_response.text
    detail = detail_response.json()
    assert detail["name"] == "Форм-факторы"
    assert len(detail["values"]) == 1
    assert detail["values"][0]["id"] == value["id"]
    assert detail["values"][0]["value"] == "ATX"

    update_response = app_client.patch(
        f"/database/enumerations/{enumeration['id']}",
        json={"name": "Форматы материнских плат", "description": None},
        headers=admin_headers,
    )
    assert update_response.status_code == 200, update_response.text
    assert update_response.json()["name"] == "Форматы материнских плат"

    value_response = app_client.patch(
        f"/database/enumeration-values/{value['id']}",
        json={
            "item_type": "value",
            "value": "Micro-ATX",
            "child_enum_id": None,
            "priority": 5,
            "description": "Уменьшенный форм-фактор",
        },
        headers=admin_headers,
    )
    assert value_response.status_code == 200, value_response.text
    assert value_response.json()["value"] == "Micro-ATX"
    assert value_response.json()["priority"] == 5

    delete_value_response = app_client.delete(
        f"/database/enumeration-values/{value['id']}",
        headers=admin_headers,
    )
    assert delete_value_response.status_code == 200, delete_value_response.text
    delete_enum_response = app_client.delete(
        f"/database/enumerations/{enumeration['id']}",
        headers=admin_headers,
    )
    assert delete_enum_response.status_code == 200, delete_enum_response.text
    missing_response = app_client.get(f"/database/enumerations/{enumeration['id']}")
    assert missing_response.status_code == 404, missing_response.text


def test_nested_enumeration_returns_child_details(api) -> None:
    parent = api.create_enumeration("Серверные форм-факторы")
    child = api.create_enumeration("ATX", "Полноразмерные платы")

    link = api.create_enumeration_value(
        parent["id"],
        child_enum_id=child["id"],
        priority=3,
    )

    assert link["enum_id"] == parent["id"]
    assert link["item_type"] == "enum"
    assert link["value"] is None
    assert link["child_enum_id"] == child["id"]
    assert link["child_name"] == "ATX"
    assert link["child_description"] == "Полноразмерные платы"

    detail_response = api.client.get(f"/database/enumerations/{parent['id']}")
    assert detail_response.status_code == 200, detail_response.text
    assert detail_response.json()["values"] == [link]


def test_enumeration_rejects_self_child_and_cycles(api) -> None:
    first = api.create_enumeration("Первое")
    second = api.create_enumeration("Второе")
    api.create_enumeration_value(first["id"], child_enum_id=second["id"])

    self_response = api.client.post(
        f"/database/enumerations/{first['id']}/values",
        json={"item_type": "enum", "child_enum_id": first["id"]},
        headers=api.headers,
    )
    cycle_response = api.client.post(
        f"/database/enumerations/{second['id']}/values",
        json={"item_type": "enum", "child_enum_id": first["id"]},
        headers=api.headers,
    )

    assert self_response.status_code == 400, self_response.text
    assert cycle_response.status_code == 400, cycle_response.text
    assert "цикл" in cycle_response.json()["detail"].lower()

    second_values_response = api.client.get(
        f"/database/enumerations/{second['id']}/values"
    )
    assert second_values_response.status_code == 200, second_values_response.text
    assert second_values_response.json() == []


@pytest.mark.parametrize(
    "payload",
    [
        {"item_type": "value"},
        {"item_type": "value", "value": "ATX", "child_enum_id": 1},
        {"item_type": "enum"},
        {"item_type": "enum", "value": "ATX", "child_enum_id": 1},
    ],
)
def test_enumeration_value_requires_exactly_one_payload(
    api,
    payload: dict[str, Any],
) -> None:
    enumeration = api.create_enumeration("Форм-факторы")

    response = api.client.post(
        f"/database/enumerations/{enumeration['id']}/values",
        json=payload,
        headers=api.headers,
    )

    assert response.status_code == 422, response.text
    values_response = api.client.get(
        f"/database/enumerations/{enumeration['id']}/values"
    )
    assert values_response.status_code == 200, values_response.text
    assert values_response.json() == []


def test_missing_enumerations_and_values_return_404(api) -> None:
    enumeration = api.create_enumeration("Существующее")

    missing_enum_response = api.client.get("/database/enumerations/999999")
    missing_parent_response = api.client.post(
        "/database/enumerations/999999/values",
        json={"item_type": "value", "value": "ATX"},
        headers=api.headers,
    )
    missing_child_response = api.client.post(
        f"/database/enumerations/{enumeration['id']}/values",
        json={"item_type": "enum", "child_enum_id": 999999},
        headers=api.headers,
    )
    missing_value_update_response = api.client.patch(
        "/database/enumeration-values/999999",
        json={"item_type": "value", "value": "ATX"},
        headers=api.headers,
    )
    missing_value_delete_response = api.client.delete(
        "/database/enumeration-values/999999",
        headers=api.headers,
    )

    for response in [
        missing_enum_response,
        missing_parent_response,
        missing_child_response,
        missing_value_update_response,
        missing_value_delete_response,
    ]:
        assert response.status_code == 404, response.text
        assert "не найден" in response.json()["detail"].lower()
