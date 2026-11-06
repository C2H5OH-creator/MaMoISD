from typing import Any

import pytest


def _search(api, category_id: int, filters: list[dict[str, Any]]):
    return api.client.post(
        f"/database/categories/{category_id}/products/search",
        json={"filters": filters},
    )


def _create_search_catalog(api) -> dict[str, Any]:
    category = api.create_category("Процессоры")
    other_category = api.create_category("Другая категория")
    cores = api.create_parameter("cores", parameter_type="integer")
    tdp = api.create_parameter("tdp", parameter_type="real")
    socket = api.create_parameter("socket", parameter_type="string")
    for parameter in [cores, tdp, socket]:
        api.assign_parameter(category["id"], parameter["id"])
    api.assign_parameter(other_category["id"], cores["id"])

    products = {}
    for key, name, core_count, tdp_value, socket_value in [
        ("low", "Ryzen 3", 4, 35.0, "AM4"),
        ("high", "Ryzen 7", 8, 65.0, "AM5"),
        ("server", "EPYC", 16, 105.0, "sTR5"),
    ]:
        product = api.create_product(category["id"], name)
        api.set_parameter_value(product["id"], cores["id"], {"val_int": core_count})
        api.set_parameter_value(product["id"], tdp["id"], {"val_real": tdp_value})
        api.set_parameter_value(product["id"], socket["id"], {"val_str": socket_value})
        products[key] = product

    other_product = api.create_product(other_category["id"], "Другой товар")
    api.set_parameter_value(other_product["id"], cores["id"], {"val_int": 8})

    return {
        "category": category,
        "other_category": other_category,
        "other_product": other_product,
        "cores": cores,
        "tdp": tdp,
        "socket": socket,
        "products": products,
    }


def test_search_eq_empty_result_and_category_isolation(api) -> None:
    catalog = _create_search_catalog(api)

    response = _search(
        api,
        catalog["category"]["id"],
        [{"parameter_id": catalog["cores"]["id"], "operator": "eq", "val_int": 8}],
    )
    assert response.status_code == 200, response.text
    assert [item["id"] for item in response.json()] == [catalog["products"]["high"]["id"]]
    assert catalog["other_product"]["id"] not in {item["id"] for item in response.json()}

    empty_response = _search(
        api,
        catalog["category"]["id"],
        [{"parameter_id": catalog["cores"]["id"], "operator": "eq", "val_int": 999}],
    )
    assert empty_response.status_code == 200, empty_response.text
    assert empty_response.json() == []


def test_search_contains_is_case_insensitive(api) -> None:
    catalog = _create_search_catalog(api)

    response = _search(
        api,
        catalog["category"]["id"],
        [{"parameter_id": catalog["socket"]["id"], "operator": "contains", "val_str": "am"}],
    )

    assert response.status_code == 200, response.text
    assert {item["id"] for item in response.json()} == {
        catalog["products"]["low"]["id"],
        catalog["products"]["high"]["id"],
    }


def test_search_gte_and_lte(api) -> None:
    catalog = _create_search_catalog(api)

    gte_response = _search(
        api,
        catalog["category"]["id"],
        [{"parameter_id": catalog["cores"]["id"], "operator": "gte", "val_int": 8}],
    )
    lte_response = _search(
        api,
        catalog["category"]["id"],
        [{"parameter_id": catalog["tdp"]["id"], "operator": "lte", "val_real": 65.0}],
    )

    assert gte_response.status_code == 200, gte_response.text
    assert {item["id"] for item in gte_response.json()} == {
        catalog["products"]["high"]["id"],
        catalog["products"]["server"]["id"],
    }
    assert lte_response.status_code == 200, lte_response.text
    assert {item["id"] for item in lte_response.json()} == {
        catalog["products"]["low"]["id"],
        catalog["products"]["high"]["id"],
    }


def test_search_multiple_filters_use_and(api) -> None:
    catalog = _create_search_catalog(api)

    response = _search(
        api,
        catalog["category"]["id"],
        [
            {"parameter_id": catalog["cores"]["id"], "operator": "gte", "val_int": 8},
            {"parameter_id": catalog["socket"]["id"], "operator": "contains", "val_str": "AM"},
            {"parameter_id": catalog["tdp"]["id"], "operator": "lte", "val_real": 65.0},
        ],
    )

    assert response.status_code == 200, response.text
    assert [item["id"] for item in response.json()] == [catalog["products"]["high"]["id"]]


def test_search_by_inherited_parameter(api) -> None:
    parent = api.create_category("Процессоры")
    parameter = api.create_parameter("cores", parameter_type="integer")
    api.assign_parameter(parent["id"], parameter["id"])
    child = api.create_category("AMD", parent["id"])
    product = api.create_product(child["id"], "Ryzen")
    api.set_parameter_value(product["id"], parameter["id"], {"val_int": 8})

    response = _search(
        api,
        child["id"],
        [{"parameter_id": parameter["id"], "operator": "eq", "val_int": 8}],
    )

    assert response.status_code == 200, response.text
    assert [item["id"] for item in response.json()] == [product["id"]]
    assert response.json()[0]["parameter_values"][0]["val_int"] == 8


def test_search_supports_datetime_and_enum_filters(api) -> None:
    category = api.create_category("Материнские платы")
    product = api.create_product(category["id"], "Плата")
    enumeration = api.create_enumeration("Форм-факторы")
    enum_value = api.create_enumeration_value(enumeration["id"], value="ATX")
    release = api.create_parameter("release", parameter_type="datetime")
    form_factor = api.create_parameter(
        "form_factor",
        parameter_type="enum",
        enum_id=enumeration["id"],
    )
    api.assign_parameter(category["id"], release["id"])
    api.assign_parameter(category["id"], form_factor["id"])
    api.set_parameter_value(
        product["id"],
        release["id"],
        {"val_datetime": "2024-06-01T00:00:00"},
    )
    api.set_parameter_value(
        product["id"],
        form_factor["id"],
        {"enum_value_id": enum_value["id"]},
    )

    response = _search(
        api,
        category["id"],
        [
            {
                "parameter_id": release["id"],
                "operator": "gte",
                "val_datetime": "2024-01-01T00:00:00",
            },
            {
                "parameter_id": form_factor["id"],
                "operator": "eq",
                "enum_value_id": enum_value["id"],
            },
        ],
    )

    assert response.status_code == 200, response.text
    assert [item["id"] for item in response.json()] == [product["id"]]


def test_search_rejects_missing_and_unassigned_parameters(api) -> None:
    category = api.create_category("Процессоры")
    parameter = api.create_parameter("cores", parameter_type="integer")

    missing_response = _search(
        api,
        category["id"],
        [{"parameter_id": 999999, "operator": "eq", "val_int": 8}],
    )
    unassigned_response = _search(
        api,
        category["id"],
        [{"parameter_id": parameter["id"], "operator": "eq", "val_int": 8}],
    )

    assert missing_response.status_code == 404, missing_response.text
    assert unassigned_response.status_code == 400, unassigned_response.text
    assert "не назначен" in unassigned_response.json()["detail"].lower()


def test_search_rejects_invalid_operator_for_parameter_type(api) -> None:
    catalog = _create_search_catalog(api)

    response = _search(
        api,
        catalog["category"]["id"],
        [{"parameter_id": catalog["socket"]["id"], "operator": "gte", "val_str": "AM"}],
    )

    assert response.status_code == 400, response.text
    assert response.json()["detail"] == "Недопустимый оператор фильтра для типа параметра"


@pytest.mark.parametrize(
    "filter_payload",
    [
        {"parameter_id": 1, "operator": "eq"},
        {"parameter_id": 1, "operator": "eq", "val_int": 1, "val_real": 1.0},
        {"parameter_id": 1, "operator": "between", "val_int": 1},
    ],
)
def test_search_input_validation(api, filter_payload: dict[str, Any]) -> None:
    category = api.create_category("Процессоры")

    response = _search(api, category["id"], [filter_payload])

    assert response.status_code == 422, response.text
