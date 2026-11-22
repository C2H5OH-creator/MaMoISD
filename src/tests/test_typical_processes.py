"""Раскрытие типовых техпроцессов на лету в расчётах (этап 2, Flyweight)."""
from decimal import Decimal

import pytest

from src.db import TreeError
from src.db.technology import (
    assign_typical_process,
    create_grc,
    create_operation_class,
    create_profession,
    create_typical_process,
    create_typical_process_operation,
    create_typical_process_resource,
    set_profession_rate,
)
from src.db.technology_calculation import (
    calculate_cost,
    find_technology_route,
    summarize_labor,
    summarize_materials,
)


def run(client, coro):
    return client.portal.call(lambda: coro)


@pytest.fixture
def bench(api):
    client = api.client
    context = {"client": client, "api": api}
    context["grc"] = run(client, create_grc(code="BENCH", name="Тестовый стенд"))
    context["profession"] = run(client, create_profession(code="TESTER", name="Тестировщик"))
    context["class"] = run(client, create_operation_class(code="TEST", name="Тестирование"))
    enumeration = api.create_enumeration("Квалификации")
    context["qualification"] = api.create_enumeration_value(enumeration["id"], value="Старший", priority=3)
    context["unit"] = api.create_unit("Штуки", "шт")
    context["duration"] = api.create_parameter("test_duration_min", name="Длительность теста, мин",
                                               parameter_type="integer")
    context["extra_cables"] = api.create_parameter("extra_cables", name="Дополнительные кабели, шт",
                                                   parameter_type="integer")
    category = api.create_category("Стендовые ПК", code="BENCH-PC")
    context["category"] = category
    api.assign_parameter(category["id"], context["duration"]["id"])
    api.assign_parameter(category["id"], context["extra_cables"]["id"])
    context["cable"] = api.create_product(
        api.create_category("Расходники", code="CONSUMABLES")["id"], "Тест-кабель", price="200.00",
    )
    process = run(client, create_typical_process(code="TP-BENCH", name="Типовое тестирование"))
    operation = run(client, create_typical_process_operation(
        process["id"], position=10,
        operation_class_id=context["class"]["id"], grc_id=context["grc"]["id"],
        profession_id=context["profession"]["id"], qualification_id=context["qualification"]["id"],
        setup_time=Decimal("10"), piece_time_base=Decimal("30"), piece_time_coef=Decimal("5"),
        piece_time_parameter_id=context["duration"]["id"],
    ))
    run(client, create_typical_process_resource(
        operation["id"], product_id=context["cable"]["id"], unit_id=context["unit"]["id"],
        quantity_base=Decimal("1"), quantity_coef=Decimal("0.5"),
        parameter_id=context["extra_cables"]["id"],
    ))
    context["process"] = process
    run(client, set_profession_rate(
        context["profession"]["id"], context["qualification"]["id"], Decimal("700"),
    ))
    return context


def assign_product(bench, name, with_values=True):
    api = bench["api"]
    product = api.create_product(bench["category"]["id"], name, price="0.01")
    if with_values:
        api.set_parameter_value(product["id"], bench["duration"]["id"], {"val_int": 6})
        api.set_parameter_value(product["id"], bench["extra_cables"]["id"], {"val_int": 4})
    assigned = run(bench["client"], assign_typical_process(product["id"], bench["process"]["id"]))
    assert assigned["typical_process_id"] == bench["process"]["id"]
    return product


def test_typical_process_expands_in_all_calculations(bench):
    client = bench["client"]
    product = assign_product(bench, "Стендовый ПК")
    # Тшт = 30 + 5×6 = 60 мин; норма кабеля = 1 + 0.5×4 = 3 шт.
    materials = run(client, summarize_materials(product["id"], production_quantity=Decimal("2")))
    assert len(materials["items"]) == 1
    item = materials["items"][0]
    assert item["product"]["name"] == "Тест-кабель"
    assert Decimal(item["quantity"]) == 6
    assert Decimal(item["line_cost"]) == 1200
    assert Decimal(materials["total_cost"]) == 1200
    assert materials["version_id"] is None

    labor = run(client, summarize_labor(product["id"], production_quantity=Decimal("2")))
    assert Decimal(labor["total_minutes"]) == 130  # 10 Тпз + 60×2 Тшт
    entry = labor["items"][0]
    assert entry["profession"]["name"] == "Тестировщик"
    assert entry["qualification"]["value"] == "Старший"
    assert entry["grc"]["name"] == "Тестовый стенд"
    assert entry["hourly_rate"] == Decimal("700")

    costing = run(client, calculate_cost(product["id"], production_quantity=Decimal("2")))
    assert Decimal(costing["materials"]["total_cost"]) == Decimal("1200.00")
    assert Decimal(costing["labor"]["total_cost"]) == Decimal("1516.67")  # 130/60 × 700
    assert Decimal(costing["total_cost"]) == Decimal("2716.67")

    route = run(client, find_technology_route(product["id"], production_quantity=Decimal("2")))
    node = route["nodes"][0]
    assert node["has_route"] is True
    assert node["typical_process_id"] == bench["process"]["id"]
    virtual = node["operations"][0]
    assert virtual["kind"] == "production"
    assert virtual["piece_time"] == Decimal("60")
    assert virtual["inputs"][0]["in_resource_product_name"] == "Тест-кабель"
    assert Decimal(virtual["inputs"][0]["quantity"]) == 3
    pseudo_purchase = node["operations"][1]
    assert pseudo_purchase["kind"] == "purchase"
    assert pseudo_purchase["resource_product_name"] == "Тест-кабель"


def test_typical_process_missing_parameter_value_is_calculation_error(bench):
    client = bench["client"]
    product = assign_product(bench, "Стендовый ПК без значений", with_values=False)
    with pytest.raises(TreeError, match="не задан параметр «test_duration_min»"):
        run(client, summarize_labor(product["id"], production_quantity=Decimal("1")))
    with pytest.raises(TreeError, match="не задан параметр «test_duration_min»"):
        run(client, summarize_materials(product["id"], production_quantity=Decimal("1")))
    with pytest.raises(TreeError, match="не задан параметр"):
        run(client, calculate_cost(product["id"], production_quantity=Decimal("1")))
    with pytest.raises(TreeError, match="не задан параметр"):
        run(client, find_technology_route(product["id"], production_quantity=Decimal("1")))

    # ТПП с постоянным Тшт: ошибку даёт только формула нормы расхода.
    process = run(client, create_typical_process(code="TP-CABLES", name="Только кабели"))
    operation = run(client, create_typical_process_operation(
        process["id"], position=10,
        operation_class_id=bench["class"]["id"], grc_id=bench["grc"]["id"],
        profession_id=bench["profession"]["id"], qualification_id=bench["qualification"]["id"],
        setup_time=Decimal("5"), piece_time_base=Decimal("40"), piece_time_coef=Decimal("0"),
    ))
    run(client, create_typical_process_resource(
        operation["id"], product_id=bench["cable"]["id"], unit_id=bench["unit"]["id"],
        quantity_base=Decimal("2"), quantity_coef=Decimal("1"),
        parameter_id=bench["extra_cables"]["id"],
    ))
    product_no_values = bench["api"].create_product(bench["category"]["id"], "ПК без значений кабелей", price="0.01")
    run(client, assign_typical_process(product_no_values["id"], process["id"]))
    # Раскрытие маршрута вычисляет обе формулы: не хватает и времени не будет — падают оба расчёта.
    with pytest.raises(TreeError, match="не задан параметр «extra_cables»"):
        run(client, summarize_materials(product_no_values["id"], production_quantity=Decimal("1")))
    with pytest.raises(TreeError, match="не задан параметр «extra_cables»"):
        run(client, summarize_labor(product_no_values["id"], production_quantity=Decimal("1")))


def test_typical_process_scales_with_release_quantity(bench):
    client = bench["client"]
    product = assign_product(bench, "Партия стендовых ПК")
    for quantity, cable_qty, minutes in [("1", 3, 70), ("4", 12, 250)]:
        materials = run(client, summarize_materials(product["id"], production_quantity=Decimal(quantity)))
        assert Decimal(materials["items"][0]["quantity"]) == Decimal(cable_qty)
        labor = run(client, summarize_labor(product["id"], production_quantity=Decimal(quantity)))
        assert Decimal(labor["total_minutes"]) == Decimal(minutes)
