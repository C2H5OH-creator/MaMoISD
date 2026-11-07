from typing import Any

import pytest
from sqlalchemy import event

from src.db.engine import get_engine


def _search(api, category_id: int | None = None, filters: list[dict[str, Any]] | None = None, **params):
    url = "/database/products/search"
    if category_id is not None:
        url = f"/database/categories/{category_id}/products/search"
    return api.client.post(url, json={"filters": filters or [], **params})


def _items(response) -> list[dict[str, Any]]:
    return response.json()["items"]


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
    assert [item["id"] for item in _items(response)] == [catalog["products"]["high"]["id"]]
    assert catalog["other_product"]["id"] not in {item["id"] for item in _items(response)}

    empty_response = _search(
        api,
        catalog["category"]["id"],
        [{"parameter_id": catalog["cores"]["id"], "operator": "eq", "val_int": 999}],
    )
    assert empty_response.status_code == 200, empty_response.text
    assert empty_response.json() == {"items": [], "total": 0, "limit": 24, "offset": 0}


def test_search_contains_is_case_insensitive(api) -> None:
    catalog = _create_search_catalog(api)

    response = _search(
        api,
        catalog["category"]["id"],
        [{"parameter_id": catalog["socket"]["id"], "operator": "contains", "val_str": "am"}],
    )

    assert response.status_code == 200, response.text
    assert {item["id"] for item in _items(response)} == {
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
    assert {item["id"] for item in _items(gte_response)} == {
        catalog["products"]["high"]["id"],
        catalog["products"]["server"]["id"],
    }
    assert lte_response.status_code == 200, lte_response.text
    assert {item["id"] for item in _items(lte_response)} == {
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
    assert [item["id"] for item in _items(response)] == [catalog["products"]["high"]["id"]]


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
    assert [item["id"] for item in _items(response)] == [product["id"]]
    assert _items(response)[0]["parameter_values"][0]["val_int"] == 8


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
    assert [item["id"] for item in _items(response)] == [product["id"]]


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


def test_global_search_query_category_price_and_stock(api) -> None:
    processors = api.create_category("Процессоры")
    boards = api.create_category("Платы")
    by_name = api.create_product(boards["id"], "Ryzen", price=100, quantity=0)
    by_description = api.create_product(
        boards["id"],
        "Модуль",
        price=200,
        quantity=2,
        description="Для сервера",
    )
    by_category = api.create_product(processors["id"], "CPU", price=300, quantity=1)

    for query, expected in [
        ("ryzen", by_name),
        ("СЕРВЕР", by_description),
        ("процесс", by_category),
    ]:
        response = _search(api, query=query)
        assert response.status_code == 200, response.text
        assert [item["id"] for item in _items(response)] == [expected["id"]]

    response = _search(api, min_price="150", max_price="250", in_stock_only=True)
    assert [item["id"] for item in _items(response)] == [by_description["id"]]
    assert response.json()["total"] == 1

    response = _search(api, category_id=processors["id"])
    assert [item["id"] for item in _items(response)] == [by_category["id"]]
    assert _search(api).json()["total"] == 3


def test_search_sorting_and_pagination_are_stable(api) -> None:
    category = api.create_category("Изделия")
    products = [
        api.create_product(category["id"], "b", price=20, quantity=1),
        api.create_product(category["id"], "A", price=10, quantity=3),
        api.create_product(category["id"], "a-2", price=10, quantity=2),
        api.create_product(category["id"], "C", price=30, quantity=0),
    ]
    ids = [product["id"] for product in products]
    expected = {
        "default": [ids[1], ids[2], ids[0], ids[3]],
        "name-asc": [ids[1], ids[2], ids[0], ids[3]],
        "price-asc": [ids[1], ids[2], ids[0], ids[3]],
        "price-desc": [ids[3], ids[0], ids[1], ids[2]],
        "quantity-desc": [ids[1], ids[2], ids[0], ids[3]],
    }

    for sort, expected_ids in expected.items():
        response = _search(api, sort=sort, limit=100)
        assert response.status_code == 200, response.text
        assert [item["id"] for item in _items(response)] == expected_ids

    paginated_ids = []
    for offset in range(4):
        response = _search(api, sort="price-asc", limit=1, offset=offset)
        page = response.json()
        assert page["total"] == 4
        assert page["limit"] == 1
        assert page["offset"] == offset
        paginated_ids.extend(item["id"] for item in page["items"])
    assert paginated_ids == expected["price-asc"]

    last_page = _search(api, sort="price-asc", limit=3, offset=3).json()
    assert [item["id"] for item in last_page["items"]] == [ids[3]]
    assert _search(api, limit=3, offset=4).json() == {
        "items": [],
        "total": 4,
        "limit": 3,
        "offset": 4,
    }


def test_product_get_endpoints_return_pages(api) -> None:
    category = api.create_category("Изделия")
    expensive = api.create_product(category["id"], "Дорогое", price=30)
    cheap = api.create_product(category["id"], "Дешёвое", price=10)

    response = api.client.get("/database/products?sort=price-asc&limit=1&offset=1")
    assert response.status_code == 200, response.text
    assert response.json() == {
        "items": [expensive],
        "total": 2,
        "limit": 1,
        "offset": 1,
    }

    response = api.client.get(
        f"/database/categories/{category['id']}/products-with-parameters?sort=price-asc&limit=1"
    )
    assert response.status_code == 200, response.text
    assert response.json()["items"] == [cheap]
    assert response.json()["total"] == 2


def test_like_wildcards_are_literal_in_query_and_parameter_filter(api) -> None:
    category = api.create_category("Специальные символы")
    parameter = api.create_parameter("value", parameter_type="string")
    api.assign_parameter(category["id"], parameter["id"])
    products = {}
    for key, value in [("percent", "100%"), ("underscore", "a_b"), ("slash", "a\\b")]:
        product = api.create_product(category["id"], value)
        api.set_parameter_value(product["id"], parameter["id"], {"val_str": value})
        products[key] = product
    api.create_product(category["id"], "1000")
    api.create_product(category["id"], "aXb")

    for query, key in [("%", "percent"), ("_", "underscore"), ("\\", "slash")]:
        query_response = _search(api, query=query)
        filter_response = _search(
            api,
            filters=[{"parameter_id": parameter["id"], "operator": "contains", "val_str": query}],
        )
        assert [item["id"] for item in _items(query_response)] == [products[key]["id"]]
        assert [item["id"] for item in _items(filter_response)] == [products[key]["id"]]


def test_search_uses_constant_number_of_sql_queries(api) -> None:
    category = api.create_category("Изделия")
    parameter = api.create_parameter("cores", parameter_type="integer")
    api.assign_parameter(category["id"], parameter["id"])
    for index in range(3):
        product = api.create_product(category["id"], f"Изделие {index}")
        api.set_parameter_value(product["id"], parameter["id"], {"val_int": index + 1})

    def run_search() -> tuple[Any, list[str]]:
        statements = []

        def listener(connection, cursor, statement, parameters, context, executemany):
            statements.append(statement)

        engine = get_engine()
        event.listen(engine.sync_engine, "before_cursor_execute", listener)
        try:
            response = _search(
                api,
                filters=[{"parameter_id": parameter["id"], "operator": "gte", "val_int": 1}],
                limit=100,
            )
        finally:
            event.remove(engine.sync_engine, "before_cursor_execute", listener)
        assert response.status_code == 200, response.text
        return response, statements

    first_response, first_statements = run_search()
    for index in range(3, 6):
        product = api.create_product(category["id"], f"Изделие {index}")
        api.set_parameter_value(product["id"], parameter["id"], {"val_int": index + 1})
    second_response, second_statements = run_search()

    assert len(_items(first_response)) == 3
    assert len(_items(second_response)) == 6
    assert len(first_statements) == 4
    assert len(second_statements) == len(first_statements)


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"sort": "unknown"},
        {"min_price": "20", "max_price": "10"},
    ],
)
def test_search_rejects_invalid_pagination_sort_and_price_range(api, params) -> None:
    response = _search(api, **params)
    assert response.status_code == 422, response.text
