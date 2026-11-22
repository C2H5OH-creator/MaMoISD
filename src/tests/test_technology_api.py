"""API маршрутной технологии: контракт, авторизация, русские ошибки (этап 3)."""
from decimal import Decimal

import pytest


@pytest.fixture
def workshop(api, app_client):
    """Справочники и ставки, созданные через API."""
    client = api.client
    headers = api.headers
    context = {
        "client": client, "headers": headers, "api": api,
        "department": api.client.post(
            "/database/departments",
            json={"code": "PROD", "name": "Производство", "description": "Главный цех"},
            headers=headers,
        ).json(),
        "grc": client.post(
            "/database/grcs",
            json={"code": "ASSY", "name": "Сборочный участок", "department_id": None},
            headers=headers,
        ).json(),
        "profession": client.post(
            "/database/professions",
            json={"code": "ASSEMBLER", "name": "Сборщик"},
            headers=headers,
        ).json(),
        "operation_class": client.post(
            "/database/operation-classes",
            json={"code": "ASM", "name": "Сборка"},
            headers=headers,
        ).json(),
    }
    enumeration = api.create_enumeration("Квалификации")
    context["qualification"] = api.create_enumeration_value(enumeration["id"], value="Специалист", priority=1)
    context["pieces"] = api.create_unit("Штуки", "шт")
    context["materials_category"] = api.create_category("Материалы", code="GOODS")
    context["cable"] = api.create_product(context["materials_category"]["id"], "Кабель", price="100.00")
    context["assembly_category"] = api.create_category("Сборка ПК", code="ASM-PC")
    return context


def production_payload(workshop, **overrides):
    payload = {
        "kind": "production",
        "position": 10,
        "name": "Сборка",
        "operation_class_id": workshop["operation_class"]["id"],
        "grc_id": workshop["grc"]["id"],
        "profession_id": workshop["profession"]["id"],
        "qualification_id": workshop["qualification"]["id"],
        "setup_time": "10",
        "piece_time": "20",
    }
    payload.update(overrides)
    return payload


def test_dictionaries_crud_public_read_and_admin_write(workshop, user_headers):
    client = workshop["client"]

    # Чтение справочников публично, без токена.
    response = client.get("/database/departments")
    assert response.status_code == 200, response.text
    assert [item["code"] for item in response.json()] == ["PROD"]
    assert client.get("/database/grcs").status_code == 200
    assert client.get("/database/professions").status_code == 200
    assert client.get("/database/operation-classes").status_code == 200

    # Запись без токена и с ролью user запрещена.
    payload = {"code": "WH", "name": "Склад"}
    response = client.post("/database/departments", json=payload)
    assert response.status_code in (401, 403), response.text
    response = client.post("/database/departments", json=payload, headers=user_headers)
    assert response.status_code == 403, response.text
    assert "администратора" in response.json()["detail"]

    # Админ создаёт, изменяет и удаляет.
    headers = workshop["headers"]
    response = client.post("/database/departments", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    warehouse = response.json()
    response = client.patch(
        f"/database/departments/{warehouse['id']}",
        json={"code": "WH", "name": "Склад готовой продукции", "description": None},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["name"] == "Склад готовой продукции"
    response = client.delete(f"/database/departments/{warehouse['id']}", headers=headers)
    assert response.status_code == 200, response.text

    # Дубликат обозначения — русская ошибка 400.
    response = client.post(
        "/database/departments",
        json={"code": "prod", "name": "Дубликат"},
        headers=headers,
    )
    assert response.status_code == 400, response.text
    assert "уже используется" in response.json()["detail"]

    # Отсутствующая запись — 404.
    response = client.get("/database/departments/999999")
    assert response.status_code == 404, response.text
    assert "не найдено" in response.json()["detail"]

    # Пустые обозначение/название отклоняются валидацией схемы.
    response = client.post(
        "/database/operation-classes",
        json={"code": "  ", "name": "Пустой"},
        headers=headers,
    )
    assert response.status_code == 422, response.text


def test_grc_department_link_and_operation_class_hierarchy(workshop):
    client, headers = workshop["client"], workshop["headers"]

    response = client.patch(
        f"/database/grcs/{workshop['grc']['id']}",
        json={"code": "ASSY", "name": "Сборочный участок", "department_id": workshop["department"]["id"]},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["department_id"] == workshop["department"]["id"]

    child = client.post(
        "/database/operation-classes",
        json={"code": "ASM-FINE", "name": "Тонкая сборка", "parent_id": workshop["operation_class"]["id"]},
        headers=headers,
    )
    assert child.status_code == 201, child.text
    # Перемещение класса в своего потомка отклоняется.
    response = client.patch(
        f"/database/operation-classes/{workshop['operation_class']['id']}",
        json={"code": "ASM", "name": "Сборка", "parent_id": child.json()["id"]},
        headers=headers,
    )
    assert response.status_code == 400, response.text
    assert "цикл" in response.json()["detail"].lower()


def test_profession_rates_via_api(workshop, user_headers):
    client, headers = workshop["client"], workshop["headers"]
    profession_id = workshop["profession"]["id"]
    qualification_id = workshop["qualification"]["id"]
    url = f"/database/professions/{profession_id}/rates/{qualification_id}"

    response = client.put(url, json={"hourly_rate": "450.00"}, headers=headers)
    assert response.status_code == 200, response.text
    rate = response.json()
    assert rate["profession_name"] == "Сборщик"
    assert rate["qualification"] == "Специалист"
    assert Decimal(rate["hourly_rate"]) == Decimal("450.00")

    # Повторная установка обновляет ставку (upsert).
    response = client.put(url, json={"hourly_rate": "500.00"}, headers=headers)
    assert response.status_code == 200, response.text
    assert Decimal(response.json()["hourly_rate"]) == Decimal("500.00")

    response = client.get("/database/profession-rates")
    assert response.status_code == 200, response.text
    rates = response.json()
    assert len(rates) == 1 and Decimal(rates[0]["hourly_rate"]) == Decimal("500.00")
    response = client.get(f"/database/profession-rates?profession_id={profession_id}")
    assert len(response.json()) == 1

    # Отрицательная ставка отклоняется схемой.
    response = client.put(url, json={"hourly_rate": "-1"}, headers=headers)
    assert response.status_code == 422, response.text

    # Запись ставки требует admin.
    response = client.put(url, json={"hourly_rate": "1"}, headers=user_headers)
    assert response.status_code == 403, response.text

    response = client.delete(url, headers=headers)
    assert response.status_code == 200, response.text
    assert client.get("/database/profession-rates").json() == []
    response = client.delete(url, headers=headers)
    assert response.status_code == 404, response.text


def test_route_operations_crud_and_kind_validation(workshop, user_headers):
    client, headers = workshop["client"], workshop["headers"]
    product = workshop["api"].create_product(workshop["assembly_category"]["id"], "Изделие", price="999")

    url = f"/database/products/{product['id']}/operations"
    response = client.get(url)
    assert response.status_code == 200, response.text
    assert response.json() == []

    # Производственная операция.
    response = client.post(url, json=production_payload(workshop), headers=headers)
    assert response.status_code == 201, response.text
    operation = response.json()
    assert operation["kind"] == "production"
    assert operation["operation_class_name"] == "Сборка"
    assert operation["grc_name"] == "Сборочный участок"
    assert operation["profession_name"] == "Сборщик"
    assert operation["qualification"] == "Специалист"

    # Закупная позиция.
    response = client.post(
        url,
        json={"kind": "purchase", "position": 20, "resource_product_id": workshop["cable"]["id"]},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    purchase = response.json()
    assert purchase["resource_product_name"] == "Кабель"

    # Конфликт номера позиции.
    response = client.post(url, json=production_payload(workshop, position=10), headers=headers)
    assert response.status_code == 400, response.text
    assert "уже занята" in response.json()["detail"]

    # Схема отклоняет производственную операцию без Тшт.
    response = client.post(
        url,
        json=production_payload(workshop, piece_time=None),
        headers=headers,
    )
    assert response.status_code == 422, response.text
    # Схема отклоняет Тпз у закупной позиции.
    response = client.post(
        url,
        json={
            "kind": "purchase", "position": 30,
            "resource_product_id": workshop["cable"]["id"], "setup_time": "5",
        },
        headers=headers,
    )
    assert response.status_code == 422, response.text

    # Бизнес-правила: ссылка на само изделие и на чужие справочники.
    response = client.post(
        url,
        json={"kind": "purchase", "position": 30, "resource_product_id": product["id"]},
        headers=headers,
    )
    assert response.status_code == 400, response.text
    assert "своего же маршрута" in response.json()["detail"]
    response = client.post(
        url,
        json=production_payload(workshop, position=30, operation_class_id=999999),
        headers=headers,
    )
    assert response.status_code == 404, response.text
    assert "не найден" in response.json()["detail"]

    # PATCH меняет поля; удаление существующей операции работает.
    response = client.patch(
        f"/database/route-operations/{operation['id']}",
        json=production_payload(workshop, name="Сборка корпуса", piece_time="25"),
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["name"] == "Сборка корпуса"
    assert Decimal(response.json()["piece_time"]) == Decimal("25")

    response = client.delete(f"/database/route-operations/{purchase['id']}", headers=user_headers)
    assert response.status_code == 403, response.text
    response = client.delete(f"/database/route-operations/{purchase['id']}", headers=headers)
    assert response.status_code == 200, response.text

    # Маршрут отсутствующего изделия — 404.
    response = client.get("/database/products/999999/operations")
    assert response.status_code == 404, response.text


def test_operation_inputs_resources_and_cycle_rejection(workshop):
    client, headers = workshop["client"], workshop["headers"]
    api = workshop["api"]
    product = api.create_product(workshop["assembly_category"]["id"], "Узел", price="999")
    other = api.create_product(workshop["assembly_category"]["id"], "Другой узел", price="999")

    url = f"/database/products/{product['id']}/operations"
    first = client.post(url, json=production_payload(workshop, position=10), headers=headers).json()
    second = client.post(url, json=production_payload(workshop, position=20, name="Наладка"), headers=headers).json()
    purchase = client.post(
        url, json={"kind": "purchase", "position": 30, "resource_product_id": workshop["cable"]["id"]},
        headers=headers,
    ).json()

    # Входной ресурс: производственная операция потребляет закупную позицию.
    response = client.post(
        f"/database/route-operations/{first['id']}/inputs",
        json={
            "in_operation_id": purchase["id"],
            "quantity": "2",
            "for_quantity": "1",
            "unit_id": workshop["pieces"]["id"],
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    created_input = response.json()
    assert created_input["in_resource_product_name"] == "Кабель"
    assert created_input["unit_short_name"] == "шт"

    response = client.get(f"/database/route-operations/{first['id']}/inputs")
    assert response.status_code == 200, response.text
    assert [item["id"] for item in response.json()] == [created_input["id"]]

    # Дубликат пары (out, in) отклоняется.
    response = client.post(
        f"/database/route-operations/{first['id']}/inputs",
        json={
            "in_operation_id": purchase["id"],
            "quantity": "3",
            "unit_id": workshop["pieces"]["id"],
        },
        headers=headers,
    )
    assert response.status_code == 400, response.text
    assert "уже задан" in response.json()["detail"]

    # Потребляющая операция другого изделия — ошибка бизнес-логики.
    other_op = client.post(
        f"/database/products/{other['id']}/operations",
        json=production_payload(workshop, position=10),
        headers=headers,
    ).json()
    response = client.post(
        f"/database/route-operations/{other_op['id']}/inputs",
        json={"in_operation_id": purchase["id"], "quantity": "1", "unit_id": workshop["pieces"]["id"]},
        headers=headers,
    )
    assert response.status_code == 400, response.text
    assert "того же изделия" in response.json()["detail"]

    # Цикл: second потребляет first, first не может потреблять second.
    response = client.post(
        f"/database/route-operations/{second['id']}/inputs",
        json={"in_operation_id": first["id"], "quantity": "1", "unit_id": workshop["pieces"]["id"]},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    response = client.post(
        f"/database/route-operations/{first['id']}/inputs",
        json={"in_operation_id": second["id"], "quantity": "1", "unit_id": workshop["pieces"]["id"]},
        headers=headers,
    )
    assert response.status_code == 400, response.text
    assert "цикл" in response.json()["detail"].lower()

    # Операцию, на которую ссылаются, удалить нельзя.
    response = client.delete(f"/database/route-operations/{first['id']}", headers=headers)
    assert response.status_code == 400, response.text
    assert "ссыл" in response.json()["detail"]

    # Инструмент/оснастка операции.
    tools_category = api.create_category("Инструменты и оснастка", code="TOOLS")
    screwdriver = api.create_product(tools_category["id"], "Отвёртка", price="700.00")
    response = client.post(
        f"/database/route-operations/{first['id']}/resources",
        json={"product_id": screwdriver["id"], "quantity": "1", "note": "Крестовая"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    resource = response.json()
    assert resource["product_name"] == "Отвёртка"
    response = client.get(f"/database/route-operations/{first['id']}/resources")
    assert [item["id"] for item in response.json()] == [resource["id"]]

    # Удаление входного ресурса и оснастки.
    response = client.delete(f"/database/operation-inputs/{created_input['id']}", headers=headers)
    assert response.status_code == 200, response.text
    response = client.delete(f"/database/operation-resources/{resource['id']}", headers=headers)
    assert response.status_code == 200, response.text
    response = client.delete(f"/database/operation-resources/{resource['id']}", headers=headers)
    assert response.status_code == 404, response.text


def test_calculation_endpoints_are_public_and_return_control_sums(workshop):
    client, headers = workshop["client"], workshop["headers"]
    api = workshop["api"]
    product = api.create_product(workshop["assembly_category"]["id"], "Игровой ПК", price="999999")

    url = f"/database/products/{product['id']}/operations"
    assembly = client.post(url, json=production_payload(workshop, position=10), headers=headers).json()
    client.post(
        url, json={"kind": "purchase", "position": 20, "resource_product_id": workshop["cable"]["id"]},
        headers=headers,
    )
    purchase = client.get(url).json()[1]
    client.post(
        f"/database/route-operations/{assembly['id']}/inputs",
        json={
            "in_operation_id": purchase["id"],
            "quantity": "2",
            "for_quantity": "1",
            "unit_id": workshop["pieces"]["id"],
        },
        headers=headers,
    )
    client.put(
        f"/database/professions/{workshop['profession']['id']}/rates/{workshop['qualification']['id']}",
        json={"hourly_rate": "300.00"},
        headers=headers,
    )

    # FIND_TM: публичный, корневой узел с маршрутом и входными ресурсами.
    response = client.get(
        f"/database/products/{product['id']}/technology/route",
        params={"production_quantity": "3"},
    )
    assert response.status_code == 200, response.text
    route = response.json()
    assert route["product_id"] == product["id"]
    assert route["version_id"] is None
    assert Decimal(route["production_quantity"]) == Decimal("3")
    assert len(route["nodes"]) == 1
    node = route["nodes"][0]
    assert node["level"] == 0 and node["has_route"] and node["typical_process_id"] is None
    assert node["product"]["name"] == "Игровой ПК"
    assert Decimal(node["quantity"]) == Decimal("3")
    operations = {operation["position"]: operation for operation in node["operations"]}
    assert set(operations) == {10, 20}
    assert len(operations[10]["inputs"]) == 1
    assert operations[10]["inputs"][0]["in_resource_product_name"] == "Кабель"
    assert operations[20]["inputs"] == []

    # MR_Q: нормы материалов операции.
    response = client.get(
        f"/database/route-operations/{assembly['id']}/materials",
        params={"production_quantity": "3"},
    )
    assert response.status_code == 200, response.text
    materials = response.json()
    assert materials["operation_id"] == assembly["id"]
    assert len(materials["items"]) == 1
    item = materials["items"][0]
    assert item["product"]["name"] == "Кабель"
    assert Decimal(item["quantity"]) == Decimal("6")
    assert Decimal(item["line_cost"]) == Decimal("600")

    # SUM_MR: 2 шт × 3 = 6 кабелей по 100.
    response = client.post(
        f"/database/products/{product['id']}/technology/materials",
        json={"production_quantity": "3"},
    )
    assert response.status_code == 200, response.text
    summary = response.json()
    assert len(summary["items"]) == 1
    assert Decimal(summary["items"][0]["quantity"]) == Decimal("6")
    assert Decimal(summary["total_cost"]) == Decimal("600")

    # TR_TO: Тпз 10 раз на запуск + Тшт 20 × 3 = 70 минут.
    response = client.post(
        f"/database/products/{product['id']}/technology/labor",
        json={"production_quantity": "3"},
    )
    assert response.status_code == 200, response.text
    labor = response.json()
    assert Decimal(labor["total_minutes"]) == Decimal("70")
    assert Decimal(labor["total_hours"]) == Decimal("70") / Decimal("60")
    assert len(labor["items"]) == 1
    labor_item = labor["items"][0]
    assert labor_item["profession"]["name"] == "Сборщик"
    assert labor_item["qualification"]["value"] == "Специалист"
    assert labor_item["grc"]["name"] == "Сборочный участок"
    assert Decimal(labor_item["hourly_rate"]) == Decimal("300.00")

    # Калькуляция: материалы 600 + труд 70/60 × 300 = 350.
    response = client.post(
        f"/database/products/{product['id']}/technology/costing",
        json={"production_quantity": "3"},
    )
    assert response.status_code == 200, response.text
    costing = response.json()
    assert Decimal(costing["materials"]["total_cost"]) == Decimal("600")
    assert Decimal(costing["labor"]["total_cost"]) == Decimal("350.00")
    assert Decimal(costing["total_cost"]) == Decimal("950.00")

    # Отсутствующая ставка — расчёт труда с русской диагностикой.
    client.delete(
        f"/database/professions/{workshop['profession']['id']}/rates/{workshop['qualification']['id']}",
        headers=headers,
    )
    response = client.post(
        f"/database/products/{product['id']}/technology/labor",
        json={"production_quantity": "3"},
    )
    assert response.status_code == 400, response.text
    assert "Не задана ставка" in response.json()["detail"]

    # Корневое изделие без маршрута — ошибка расчёта.
    empty = api.create_product(workshop["assembly_category"]["id"], "Без маршрута", price="1")
    response = client.post(
        f"/database/products/{empty['id']}/technology/materials",
        json={"production_quantity": "1"},
    )
    assert response.status_code == 400, response.text
    assert "не задан" in response.json()["detail"]

    # Несуществующие операция и изделие — 404.
    response = client.get("/database/route-operations/999999/materials")
    assert response.status_code == 404, response.text
    response = client.get("/database/products/999999/technology/route")
    assert response.status_code == 404, response.text


def test_typical_process_api_and_product_assignment(workshop, user_headers):
    client, headers = workshop["client"], workshop["headers"]
    api = workshop["api"]

    response = client.post(
        "/database/typical-processes",
        json={"code": "TP-TEST", "name": "Типовое тестирование сборки", "description": "Демо"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    typical = response.json()

    response = client.get("/database/typical-processes")
    assert [item["code"] for item in response.json()] == ["TP-TEST"]

    # Операция типового техпроцесса с параметрическим Тшт.
    parameter = api.create_parameter("test_duration", parameter_type="integer")
    response = client.post(
        f"/database/typical-processes/{typical['id']}/operations",
        json={
            "position": 10,
            "operation_class_id": workshop["operation_class"]["id"],
            "grc_id": workshop["grc"]["id"],
            "profession_id": workshop["profession"]["id"],
            "qualification_id": workshop["qualification"]["id"],
            "setup_time": "5",
            "piece_time_base": "30",
            "piece_time_coef": "5",
            "piece_time_parameter_id": parameter["id"],
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    tp_operation = response.json()
    assert tp_operation["piece_time_parameter_code"] == "test_duration"

    # Ресурс операции типового техпроцесса.
    response = client.post(
        f"/database/typical-process-operations/{tp_operation['id']}/resources",
        json={
            "product_id": workshop["cable"]["id"],
            "unit_id": workshop["pieces"]["id"],
            "quantity_base": "1",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    assert response.json()["parameter_code"] is None

    # Назначение изделию: параметр формулы должен быть назначен категории.
    product = api.create_product(workshop["assembly_category"]["id"], "Типовой ПК", price="999999")
    response = client.post(
        f"/database/products/{product['id']}/typical-process",
        json={"typical_process_id": typical["id"]},
        headers=headers,
    )
    assert response.status_code == 400, response.text
    assert "не назначен категории" in response.json()["detail"]

    api.assign_parameter(workshop["assembly_category"]["id"], parameter["id"])
    response = client.post(
        f"/database/products/{product['id']}/typical-process",
        json={"typical_process_id": typical["id"]},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assigned = response.json()
    assert assigned["typical_process_id"] == typical["id"]
    assert assigned["name"] == "Типовой ПК"

    # Запись без admin запрещена.
    response = client.post(
        f"/database/products/{product['id']}/typical-process",
        json={"typical_process_id": typical["id"]},
        headers=user_headers,
    )
    assert response.status_code == 403, response.text

    # У изделия с типовым техпроцессом не может быть собственного маршрута.
    response = client.post(
        f"/database/products/{product['id']}/operations",
        json=production_payload(workshop),
        headers=headers,
    )
    assert response.status_code == 400, response.text
    assert "типовым техпроцессом" in response.json()["detail"]

    # FIND_TM раскрывает типовой техпроцесс: строковые псевдо-ID и нормы по формуле.
    api.set_parameter_value(product["id"], parameter["id"], {"val_int": 6})
    response = client.get(f"/database/products/{product['id']}/technology/route")
    assert response.status_code == 200, response.text
    node = response.json()["nodes"][0]
    assert node["typical_process_id"] == typical["id"]
    (tp_op,) = [op for op in node["operations"] if op["kind"] == "production"]
    assert isinstance(tp_op["id"], str) and tp_op["id"].startswith("tp-operation-")
    assert Decimal(tp_op["piece_time"]) == Decimal("60")
    (pseudo_purchase,) = [op for op in node["operations"] if op["kind"] == "purchase"]
    assert pseudo_purchase["id"].startswith("tp-resource-")
    assert pseudo_purchase["resource_product_name"] == "Кабель"
    (embedded_input,) = tp_op["inputs"]
    assert embedded_input["in_operation_id"] == pseudo_purchase["id"]
    assert Decimal(embedded_input["quantity"]) == Decimal("1")

    # Используемый типовой техпроцесс неизменяем.
    response = client.patch(
        f"/database/typical-processes/{typical['id']}",
        json={"code": "TP-TEST", "name": "Другое название"},
        headers=headers,
    )
    assert response.status_code == 400, response.text
    assert "неизменяем" in response.json()["detail"]

    # Убираем типовой техпроцесс — собственный маршрут становится возможен.
    response = client.delete(f"/database/products/{product['id']}/typical-process", headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["typical_process_id"] is None
    response = client.post(
        f"/database/products/{product['id']}/operations",
        json=production_payload(workshop),
        headers=headers,
    )
    assert response.status_code == 201, response.text
