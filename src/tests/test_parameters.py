from datetime import datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

VALUE_FIELDS = {"val_real", "val_int", "val_str", "val_datetime", "enum_value_id"}


def _put_value(api, product_id: int, parameter_id: int, payload: dict[str, Any]):
    return api.client.put(
        f"/database/products/{product_id}/parameters/{parameter_id}",
        json=payload,
        headers=api.headers,
    )


def test_parameter_inherits_to_existing_and_new_descendants(api) -> None:
    parent = api.create_category("Процессоры")
    existing_child = api.create_category("AMD", parent["id"])
    existing_grandchild = api.create_category("Ryzen", existing_child["id"])
    parameter = api.create_parameter("cores", parameter_type="integer")

    assigned = api.assign_parameter(
        parent["id"],
        parameter["id"],
        priority=10,
        is_required=True,
        min_value=1,
        max_value=128,
    )

    assert assigned["category_id"] == parent["id"]
    assert assigned["is_inherited"] is False
    assert assigned["source_category_id"] is None
    assert assigned["is_required"] is True
    assert assigned["priority"] == 10
    assert assigned["min_value"] == 1.0
    assert assigned["max_value"] == 128.0

    for category_id in [existing_child["id"], existing_grandchild["id"]]:
        response = api.client.get(f"/database/categories/{category_id}/parameters")
        assert response.status_code == 200, response.text
        inherited = response.json()
        assert len(inherited) == 1
        assert inherited[0]["parameter_id"] == parameter["id"]
        assert inherited[0]["is_inherited"] is True
        assert inherited[0]["source_category_id"] == parent["id"]
        assert inherited[0]["is_required"] is True
        assert inherited[0]["min_value"] == 1.0
        assert inherited[0]["max_value"] == 128.0

    new_child = api.create_category("Intel", parent["id"])
    new_child_response = api.client.get(
        f"/database/categories/{new_child['id']}/parameters"
    )
    assert new_child_response.status_code == 200, new_child_response.text
    new_child_parameters = new_child_response.json()
    assert len(new_child_parameters) == 1
    assert new_child_parameters[0]["parameter_id"] == parameter["id"]
    assert new_child_parameters[0]["is_inherited"] is True
    assert new_child_parameters[0]["source_category_id"] == parent["id"]


def test_copied_parameter_settings_are_independent(api) -> None:
    parent = api.create_category("Процессоры")
    parameter = api.create_parameter("cores", parameter_type="integer")
    parent_assignment = api.assign_parameter(
        parent["id"], parameter["id"], priority=10, min_value=1, max_value=128
    )
    child = api.create_category("Серверные", parent["id"])
    child_response = api.client.get(f"/database/categories/{child['id']}/parameters")
    assert child_response.status_code == 200, child_response.text
    child_assignment = child_response.json()[0]

    parent_response = api.client.patch(
        f"/database/category-parameters/{parent_assignment['id']}",
        json={"priority": 20, "is_required": True, "min_value": 2, "max_value": 64},
        headers=api.headers,
    )
    assert parent_response.status_code == 200, parent_response.text
    parent_snapshot = api.client.get(f"/database/categories/{parent['id']}/parameters")
    assert parent_snapshot.status_code == 200, parent_snapshot.text
    assert parent_snapshot.json()[0]["min_value"] == 2
    assert parent_snapshot.json()[0]["max_value"] == 64
    unchanged_child = api.client.get(f"/database/categories/{child['id']}/parameters")
    assert unchanged_child.status_code == 200, unchanged_child.text
    assert unchanged_child.json() == [child_assignment]

    edited_child = api.client.patch(
        f"/database/category-parameters/{child_assignment['id']}",
        json={"priority": 30, "is_required": False, "min_value": 4, "max_value": 256},
        headers=api.headers,
    )
    assert edited_child.status_code == 200, edited_child.text
    unchanged_parent = api.client.get(f"/database/categories/{parent['id']}/parameters")
    assert unchanged_parent.status_code == 200, unchanged_parent.text
    assert unchanged_parent.json() == parent_snapshot.json()


def test_copy_from_parent_adds_missing_parameters_without_overwriting(api) -> None:
    parent = api.create_category("Процессоры")
    parameter = api.create_parameter("cores", parameter_type="integer")
    api.assign_parameter(parent["id"], parameter["id"], min_value=1, max_value=128)
    child = api.create_category("Серверные", parent["id"])
    child_response = api.client.get(f"/database/categories/{child['id']}/parameters")
    assert child_response.status_code == 200, child_response.text
    copied_assignment = child_response.json()[0]

    removed = api.client.delete(
        f"/database/category-parameters/{copied_assignment['id']}", headers=api.headers
    )
    assert removed.status_code == 200, removed.text
    restored = api.client.post(
        f"/database/categories/{child['id']}/parameters/copy-from-parent",
        headers=api.headers,
    )
    assert restored.status_code == 200, restored.text
    assert len(restored.json()) == 1
    assignment = restored.json()[0]
    assert assignment["parameter_id"] == parameter["id"]
    assert assignment["min_value"] == 1
    assert assignment["max_value"] == 128

    edited = api.client.patch(
        f"/database/category-parameters/{assignment['id']}",
        json={"priority": 30, "is_required": True, "min_value": 4, "max_value": 256},
        headers=api.headers,
    )
    assert edited.status_code == 200, edited.text
    child_snapshot = api.client.get(f"/database/categories/{child['id']}/parameters")
    assert child_snapshot.status_code == 200, child_snapshot.text
    assert child_snapshot.json()[0]["priority"] == 30
    assert child_snapshot.json()[0]["is_required"] is True
    assert child_snapshot.json()[0]["min_value"] == 4
    assert child_snapshot.json()[0]["max_value"] == 256
    for _ in range(2):
        repeated = api.client.post(
            f"/database/categories/{child['id']}/parameters/copy-from-parent",
            headers=api.headers,
        )
        assert repeated.status_code == 200, repeated.text
        assert repeated.json() == child_snapshot.json()


def test_all_parameter_value_types(api) -> None:
    category = api.create_category("Комплектующие")
    product = api.create_product(category["id"], "Товар")
    unit = api.create_unit("Ватты", "Вт")
    enumeration = api.create_enumeration("Сокеты")
    enum_value = api.create_enumeration_value(enumeration["id"], value="AM5")

    parameters = {
        "val_int": api.create_parameter(
            "cores",
            parameter_type="integer",
            unit_id=unit["id"],
        ),
        "val_real": api.create_parameter(
            "tdp",
            parameter_type="real",
            unit_id=unit["id"],
        ),
        "val_str": api.create_parameter("socket", parameter_type="string"),
        "val_datetime": api.create_parameter("release_date", parameter_type="datetime"),
        "enum_value_id": api.create_parameter(
            "socket_enum",
            parameter_type="enum",
            enum_id=enumeration["id"],
        ),
    }
    values = {
        "val_int": 8,
        "val_real": 65.5,
        "val_str": "AM5",
        "val_datetime": "2025-01-02T03:04:05",
        "enum_value_id": enum_value["id"],
    }

    for field, parameter in parameters.items():
        api.assign_parameter(category["id"], parameter["id"])
        saved = api.set_parameter_value(
            product["id"],
            parameter["id"],
            {field: values[field]},
        )
        assert saved["parameter_id"] == parameter["id"]
        for value_field in VALUE_FIELDS:
            if value_field == field:
                assert saved[value_field] == values[field]
            else:
                assert saved[value_field] is None
        assert saved["parameter"]["id"] == parameter["id"]

    values_response = api.client.get(f"/database/products/{product['id']}/parameters")
    assert values_response.status_code == 200, values_response.text
    saved_values = values_response.json()
    assert len(saved_values) == len(parameters)
    assert {item["parameter_id"] for item in saved_values} == {
        item["id"] for item in parameters.values()
    }
    datetime_value = next(
        item for item in saved_values if item["parameter_id"] == parameters["val_datetime"]["id"]
    )
    assert datetime.fromisoformat(datetime_value["val_datetime"]) == datetime(2025, 1, 2, 3, 4, 5)


def test_parameter_value_upsert_and_delete(api) -> None:
    category = api.create_category("Процессоры")
    product = api.create_product(category["id"], "Процессор")
    parameter = api.create_parameter("cores", parameter_type="integer")
    api.assign_parameter(category["id"], parameter["id"])

    first = api.set_parameter_value(product["id"], parameter["id"], {"val_int": 4})
    second = api.set_parameter_value(product["id"], parameter["id"], {"val_int": 8})

    assert second["id"] == first["id"]
    assert second["val_int"] == 8
    values_response = api.client.get(f"/database/products/{product['id']}/parameters")
    assert values_response.status_code == 200, values_response.text
    assert len(values_response.json()) == 1

    delete_response = api.client.delete(
        f"/database/products/{product['id']}/parameters/{parameter['id']}",
        headers=api.headers,
    )
    assert delete_response.status_code == 200, delete_response.text
    empty_response = api.client.get(f"/database/products/{product['id']}/parameters")
    assert empty_response.status_code == 200, empty_response.text
    assert empty_response.json() == []


def test_unassigned_parameter_and_wrong_value_type_are_rejected(api) -> None:
    category = api.create_category("Процессоры")
    product = api.create_product(category["id"], "Процессор")
    assigned = api.create_parameter("cores", parameter_type="integer")
    unassigned = api.create_parameter("socket", parameter_type="string")
    api.assign_parameter(category["id"], assigned["id"])

    unassigned_response = _put_value(
        api,
        product["id"],
        unassigned["id"],
        {"val_str": "AM5"},
    )
    wrong_type_response = _put_value(
        api,
        product["id"],
        assigned["id"],
        {"val_str": "8"},
    )

    assert unassigned_response.status_code == 400, unassigned_response.text
    assert wrong_type_response.status_code == 400, wrong_type_response.text
    assert "не назначен" in unassigned_response.json()["detail"].lower()
    values_response = api.client.get(f"/database/products/{product['id']}/parameters")
    assert values_response.status_code == 200, values_response.text
    assert values_response.json() == []


@pytest.mark.parametrize(
    ("parameter_type", "too_low", "too_high", "lower_bound", "upper_bound"),
    [
        (
            "integer",
            {"val_int": 0},
            {"val_int": 11},
            {"val_int": 1},
            {"val_int": 10},
        ),
        (
            "real",
            {"val_real": 0.99},
            {"val_real": 10.01},
            {"val_real": 1.0},
            {"val_real": 10.0},
        ),
    ],
)
def test_numeric_parameter_bounds(
    api,
    parameter_type: str,
    too_low: dict[str, Any],
    too_high: dict[str, Any],
    lower_bound: dict[str, Any],
    upper_bound: dict[str, Any],
) -> None:
    category = api.create_category("Процессоры")
    product = api.create_product(category["id"], "Процессор")
    parameter = api.create_parameter("numeric", parameter_type=parameter_type)
    api.assign_parameter(
        category["id"],
        parameter["id"],
        min_value=1,
        max_value=10,
    )

    low_response = _put_value(api, product["id"], parameter["id"], too_low)
    high_response = _put_value(api, product["id"], parameter["id"], too_high)
    assert low_response.status_code == 400, low_response.text
    assert high_response.status_code == 400, high_response.text

    empty_response = api.client.get(f"/database/products/{product['id']}/parameters")
    assert empty_response.status_code == 200, empty_response.text
    assert empty_response.json() == []

    api.set_parameter_value(product["id"], parameter["id"], lower_bound)
    boundary_value = api.set_parameter_value(product["id"], parameter["id"], upper_bound)
    value_field, expected = next(iter(upper_bound.items()))
    assert boundary_value[value_field] == expected
    for other_field in VALUE_FIELDS - {value_field}:
        assert boundary_value[other_field] is None


def test_enum_parameter_rejects_value_from_another_enumeration(api) -> None:
    category = api.create_category("Материнские платы")
    product = api.create_product(category["id"], "Материнская плата")
    expected_enum = api.create_enumeration("Ожидаемые значения")
    other_enum = api.create_enumeration("Чужие значения")
    expected_value = api.create_enumeration_value(expected_enum["id"], value="ATX")
    other_value = api.create_enumeration_value(other_enum["id"], value="E-ATX")
    parameter = api.create_parameter(
        "form_factor",
        parameter_type="enum",
        enum_id=expected_enum["id"],
    )
    api.assign_parameter(category["id"], parameter["id"])

    wrong_response = _put_value(
        api,
        product["id"],
        parameter["id"],
        {"enum_value_id": other_value["id"]},
    )
    assert wrong_response.status_code == 400, wrong_response.text

    saved = api.set_parameter_value(
        product["id"],
        parameter["id"],
        {"enum_value_id": expected_value["id"]},
    )
    assert saved["enum_value_id"] == expected_value["id"]


@pytest.mark.parametrize("payload", [{}, {"val_int": 1, "val_real": 1.0}])
def test_parameter_value_requires_exactly_one_field(api, payload: dict[str, Any]) -> None:
    category = api.create_category("Процессоры")
    product = api.create_product(category["id"], "Процессор")
    parameter = api.create_parameter("cores", parameter_type="integer")
    api.assign_parameter(category["id"], parameter["id"])

    response = _put_value(api, product["id"], parameter["id"], payload)

    assert response.status_code == 422, response.text
    values_response = api.client.get(f"/database/products/{product['id']}/parameters")
    assert values_response.status_code == 200, values_response.text
    assert values_response.json() == []


@pytest.mark.parametrize(
    "payload",
    [
        {
            "code": "string_with_unit",
            "name": "Строка с единицей",
            "parameter_type": "string",
            "unit_id": 1,
        },
        {
            "code": "enum_without_reference",
            "name": "Enum без ссылки",
            "parameter_type": "enum",
        },
        {
            "code": "integer_with_enum",
            "name": "Integer с enum",
            "parameter_type": "integer",
            "enum_id": 1,
        },
    ],
)
def test_parameter_reference_validation(
    app_client: TestClient,
    api,
    payload: dict[str, Any],
) -> None:
    response = api.client.post(
        "/database/parameters",
        json=payload,
        headers=api.headers,
    )

    assert response.status_code == 422, response.text
    list_response = app_client.get("/database/parameters")
    assert list_response.status_code == 200, list_response.text
    assert list_response.json() == []
