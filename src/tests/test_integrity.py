from decimal import Decimal
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest


def _status(api, product_id, status):
    return api.client.patch(f"/database/products/{product_id}/status", json={"status": status}, headers=api.headers)


def test_required_parameters_are_enforced_only_for_active_products(api):
    category = api.create_category("Процессоры")
    parameter = api.create_parameter("cores", parameter_type="integer")
    api.assign_parameter(category["id"], parameter["id"], is_required=True, min_value=1, max_value=128)
    product = api.create_product(category["id"], "Процессор")
    assert product["status"] == "draft"
    rejected = _status(api, product["id"], "active")
    assert rejected.status_code == 400, rejected.text
    assert "обязательный" in rejected.json()["detail"]
    assert api.client.get(f"/database/products/{product['id']}").json()["status"] == "draft"
    api.set_parameter_value(product["id"], parameter["id"], {"val_int": 8})
    assert _status(api, product["id"], "active").status_code == 200
    path = f"/database/products/{product['id']}/parameters/{parameter['id']}"
    deleted = api.client.delete(path, headers=api.headers)
    assert deleted.status_code == 400, deleted.text
    assert api.client.get(f"/database/products/{product['id']}/parameters").json()[0]["val_int"] == 8
    assert _status(api, product["id"], "draft").status_code == 200
    assert api.client.delete(path, headers=api.headers).status_code == 200


def test_metadata_bounds_and_product_move_cannot_invalidate_values(api):
    category = api.create_category("Процессоры")
    target = api.create_category("Серверные")
    parameter = api.create_parameter("cores", parameter_type="integer")
    assignment = api.assign_parameter(category["id"], parameter["id"], min_value=1, max_value=128)
    product = api.create_product(category["id"], "Процессор")
    api.set_parameter_value(product["id"], parameter["id"], {"val_int": 8})
    metadata = {key: parameter[key] for key in ["code","name","description","parameter_type","unit_id","enum_id"]}
    metadata["parameter_type"] = "string"
    response = api.client.patch(f"/database/parameters/{parameter['id']}", json=metadata, headers=api.headers)
    assert response.status_code == 400, response.text
    assert api.client.get(f"/database/parameters/{parameter['id']}").json()["parameter_type"] == "integer"
    response = api.client.patch(f"/database/category-parameters/{assignment['id']}", json={"min_value": "16", "max_value": "128"}, headers=api.headers)
    assert response.status_code == 400, response.text
    bounds = api.client.get(f"/database/categories/{category['id']}/parameters").json()[0]
    assert Decimal(bounds["min_value"]) == 1
    move_path = f"/database/products/{product['id']}/move"
    assert api.client.patch(move_path, json={"new_category_id": target["id"]}, headers=api.headers).status_code == 400
    api.assign_parameter(target["id"], parameter["id"], min_value=1, max_value=4)
    assert api.client.patch(move_path, json={"new_category_id": target["id"]}, headers=api.headers).status_code == 400
    target_assignment = api.client.get(f"/database/categories/{target['id']}/parameters").json()[0]
    assert api.client.patch(f"/database/category-parameters/{target_assignment['id']}", json={"min_value": "1", "max_value": "16"}, headers=api.headers).status_code == 200
    assert api.client.patch(move_path, json={"new_category_id": target["id"]}, headers=api.headers).status_code == 200
    assert api.client.get(f"/database/products/{product['id']}/parameters").json()[0]["val_int"] == 8


def test_new_required_assignment_or_copy_cannot_break_active_product(api):
    parent = api.create_category("Родитель")
    child = api.create_category("Потомок", parent["id"])
    product = api.create_product(child["id"], "Изделие")
    assert _status(api, product["id"], "active").status_code == 200
    parameter = api.create_parameter("cores", parameter_type="integer")
    api.assign_parameter(parent["id"], parameter["id"], is_required=True)
    copied = api.client.post(f"/database/categories/{parent['id']}/parameters/copy-to-descendants", headers=api.headers)
    assert copied.status_code == 400, copied.text
    assert api.client.get(f"/database/categories/{child['id']}/parameters").json() == []
    assert _status(api, product["id"], "draft").status_code == 200
    assert api.client.post(f"/database/categories/{parent['id']}/parameters/copy-to-descendants", headers=api.headers).json() == {"copied_count": 1}


def test_nested_enum_values_and_used_positions_are_protected(api):
    parent = api.create_enumeration("Форматы")
    child = api.create_enumeration("Серверные форматы")
    value = api.create_enumeration_value(child["id"], value="ATX")
    link = api.create_enumeration_value(parent["id"], child_enum_id=child["id"])
    category = api.create_category("Платы")
    parameter = api.create_parameter("form", parameter_type="enum", enum_id=parent["id"])
    api.assign_parameter(category["id"], parameter["id"])
    product = api.create_product(category["id"], "Плата")
    api.set_parameter_value(product["id"], parameter["id"], {"enum_value_id": value["id"]})
    deletion = api.client.delete(f"/database/enumeration-values/{link['id']}", headers=api.headers)
    assert deletion.status_code == 400, deletion.text
    unrelated = api.create_enumeration("Другие форматы")
    change = api.client.patch(f"/database/enumeration-values/{value['id']}", json={"item_type": "enum", "child_enum_id": unrelated["id"], "priority": 0}, headers=api.headers)
    assert change.status_code == 400, change.text
    assert "используемое" in change.json()["detail"]
    assert api.client.get(f"/database/products/{product['id']}/parameters").json()[0]["enum_value_id"] == value["id"]


def test_units_keep_case_sensitive_symbols_and_used_definitions(api):
    milli = api.create_unit("Милливатт", "мВт")
    mega = api.create_unit("Мегаватт", "МВт")
    assert milli["id"] != mega["id"]
    category = api.create_category("Питание", quantity_unit_id=milli["id"])
    product = api.create_product(category["id"], "Ресурс")
    changed = api.client.patch(f"/database/categories/{category['id']}", json={"quantity_unit_id": mega["id"]}, headers=api.headers)
    assert changed.status_code == 400, changed.text
    renamed = api.client.patch(f"/database/measurement-units/{milli['id']}", json={"full_name": "Другая величина", "short_name": "кг", "description": None}, headers=api.headers)
    assert renamed.status_code == 400, renamed.text
    assert api.client.get(f"/database/products/{product['id']}").json()["category_id"] == category["id"]


def test_decimal_values_roundtrip_without_float_loss(api):
    category = api.create_category("Точные числа")
    product = api.create_product(category["id"], "Изделие", price="9999999999.99")
    assert product["price"] == "9999999999.99"
    parameter = api.create_parameter("precise", parameter_type="real")
    api.assign_parameter(category["id"], parameter["id"], min_value="0.000001", max_value="999999999999.999999")
    saved = api.set_parameter_value(product["id"], parameter["id"], {"val_real": "123456789012.123456"})
    assert saved["val_real"] == "123456789012.123456"
    search = api.client.post(f"/database/categories/{category['id']}/products/search", json={"filters": [{"parameter_id": parameter["id"], "val_real": "123456789012.123456"}]})
    assert search.status_code == 200, search.text
    assert search.json()["items"][0]["id"] == product["id"]


@pytest.mark.parametrize("value", ["NaN", "Infinity", "0.0000001", "1000000000000"])
def test_invalid_decimal_values_are_rejected(api, value):
    category = api.create_category("Проверка чисел")
    parameter = api.create_parameter("number", parameter_type="real")
    api.assign_parameter(category["id"], parameter["id"])
    product = api.create_product(category["id"], "Изделие")
    response = api.client.put(f"/database/products/{product['id']}/parameters/{parameter['id']}", json={"val_real": value}, headers=api.headers)
    assert response.status_code == 422, response.text


@pytest.mark.parametrize("kind", ["unit", "enum"])
def test_used_parameter_unit_or_enum_cannot_be_redefined(api, kind):
    category = api.create_category("Изделия")
    product = api.create_product(category["id"], "Изделие")
    if kind == "unit":
        first = api.create_unit("Ватт", "Вт")
        second = api.create_unit("Киловатт", "кВт")
        parameter = api.create_parameter("power", parameter_type="real", unit_id=first["id"])
        field, value, metadata_field = "val_real", "12.5", "unit_id"
    else:
        first = api.create_enumeration("Первое")
        second = api.create_enumeration("Второе")
        enum_value = api.create_enumeration_value(first["id"], value="Значение")
        parameter = api.create_parameter("choice", parameter_type="enum", enum_id=first["id"])
        field, value, metadata_field = "enum_value_id", enum_value["id"], "enum_id"
    api.assign_parameter(category["id"], parameter["id"])
    api.set_parameter_value(product["id"], parameter["id"], {field: value})
    payload = {key: parameter[key] for key in ["code","name","description","parameter_type","unit_id","enum_id"]}
    payload[metadata_field] = second["id"]
    response = api.client.patch(f"/database/parameters/{parameter['id']}", json=payload, headers=api.headers)
    assert response.status_code == 400, response.text
    assert api.client.get(f"/database/parameters/{parameter['id']}").json()[metadata_field] == first["id"]


@pytest.mark.parametrize("scenario", ["unique_name", "shared_parameter", "upsert"])
def test_concurrent_api_writes_preserve_uniqueness(api, scenario):
    category = api.create_category("Параллельные изменения")
    barrier = Barrier(2)
    if scenario == "upsert":
        product = api.create_product(category["id"], "Изделие")
        parameter = api.create_parameter("cores", parameter_type="integer")
        api.assign_parameter(category["id"], parameter["id"])
    elif scenario == "shared_parameter":
        parameter = api.create_parameter("socket")
        api.assign_parameter(category["id"], parameter["id"])

    def writer(index):
        barrier.wait(timeout=10)
        if scenario == "upsert":
            return api.client.put(f"/database/products/{product['id']}/parameters/{parameter['id']}", json={"val_int": 8 + index}, headers=api.headers)
        name = ["Race", "race"][index] if scenario == "unique_name" else f"Товар {index}"
        parameter_values = [{"parameter_id": parameter["id"], "val_str": "AM5"}] if scenario == "shared_parameter" else []
        return api.client.post("/database/products", json={"category_id": category["id"], "name": name, "price": "1.00", "quantity": 0, "parameter_values": parameter_values}, headers=api.headers)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(writer, [0, 1]))
    if scenario == "unique_name":
        assert sorted(response.status_code for response in results) == [201, 400]
        assert api.client.get("/database/products").json()["total"] == 1
    elif scenario == "shared_parameter":
        assert all(response.status_code == 201 for response in results), [r.text for r in results]
        assert results[0].json()["parameter_values"][0]["parameter_id"] == results[1].json()["parameter_values"][0]["parameter_id"]
        assert len(api.client.get("/database/parameters").json()) == 1
    else:
        assert all(response.status_code == 200 for response in results), [r.text for r in results]
        values = api.client.get(f"/database/products/{product['id']}/parameters").json()
        assert len(values) == 1 and values[0]["val_int"] in {8, 9}


def test_product_status_requires_admin_and_valid_payload(api, user_headers):
    category = api.create_category("Изделия")
    product = api.create_product(category["id"], "Изделие")
    path = f"/database/products/{product['id']}/status"
    assert api.client.patch(path, json={"status": "active"}).status_code == 401
    assert api.client.patch(path, json={"status": "active"}, headers=user_headers).status_code == 403
    assert api.client.patch(path, json={"status": "unknown"}, headers=api.headers).status_code == 422
    assert _status(api, 999999, "active").status_code == 404
