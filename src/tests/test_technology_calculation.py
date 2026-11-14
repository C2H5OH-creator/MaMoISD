"""Расчёты маршрутной технологии: MR_Q, SUM_MR, TR_TO и калькуляция (этап 2)."""
from decimal import Decimal

import pytest

from src.db import TreeError
from src.db.technology import (
    create_grc,
    create_operation_class,
    create_operation_input,
    create_profession,
    create_route_operation,
    set_profession_rate,
)
from src.db.technology_calculation import (
    calculate_cost,
    operation_materials,
    summarize_labor,
    summarize_materials,
)
from src.tests.test_bom_tree import make_item, make_version


def run(client, coro):
    return client.portal.call(lambda: coro)


@pytest.fixture
def workshop(api, app_client, admin_headers):
    client = api.client
    context = {
        "client": client, "app_client": app_client, "admin_headers": admin_headers, "api": api,
        "grcs": {
            "Склад": run(client, create_grc(code="WH", name="Склад")),
            "Сборочный участок": run(client, create_grc(code="ASSY", name="Сборочный участок")),
            "Тестовый стенд": run(client, create_grc(code="BENCH", name="Тестовый стенд")),
        },
        "professions": {
            "Комплектовщик": run(client, create_profession(code="PICKER", name="Комплектовщик")),
            "Сборщик": run(client, create_profession(code="ASSEMBLER", name="Сборщик")),
            "Тестировщик": run(client, create_profession(code="TESTER", name="Тестировщик")),
            "Упаковщик": run(client, create_profession(code="PACKER", name="Упаковщик")),
        },
        "classes": {
            "Комплектация": run(client, create_operation_class(code="PICK", name="Комплектация")),
            "Сборка": run(client, create_operation_class(code="ASM", name="Сборка")),
            "Тестирование": run(client, create_operation_class(code="TEST", name="Тестирование")),
        },
    }
    enumeration = api.create_enumeration("Квалификации")
    context["qualifications"] = {
        name: api.create_enumeration_value(enumeration["id"], value=name, priority=priority)
        for priority, name in enumerate(["Стажёр", "Специалист", "Старший"], start=1)
    }
    context["pieces"] = api.create_unit("Штуки", "шт")
    context["grams"] = api.create_unit("Граммы", "г")
    goods = api.create_category("Материалы", code="GOODS")
    context["materials"] = {
        "Кабель": api.create_product(goods["id"], "Кабель", price="100.00"),
        "Винты": api.create_product(goods["id"], "Винты", price="10.00"),
        "Паста": api.create_product(goods["id"], "Паста", price="50.00"),
    }
    context["assembly_category"] = api.create_category("Сборка ПК", code="ASM-PC")
    return context


def production(workshop, *, cls, grc, prof, qual="Специалист", setup, piece):
    return {
        "kind": "production",
        "operation_class_id": workshop["classes"][cls]["id"],
        "grc_id": workshop["grcs"][grc]["id"],
        "profession_id": workshop["professions"][prof]["id"],
        "qualification_id": workshop["qualifications"][qual]["id"],
        "setup_time": Decimal(setup), "piece_time": Decimal(piece),
    }


@pytest.fixture
def computer(workshop):
    """ПК из узла ×2 и прочего изделия без маршрута; контрольные суммы сведены вручную."""
    client, api = workshop["client"], workshop["api"]
    pieces, grams = workshop["pieces"], workshop["grams"]
    materials = workshop["materials"]

    node_product = api.create_product(workshop["assembly_category"]["id"], "Узел", price="99999")
    node_pick = run(client, create_route_operation(
        node_product["id"], position=10, name="Комплектация узла",
        **production(workshop, cls="Комплектация", grc="Склад", prof="Комплектовщик", setup="10", piece="20"),
    ))
    node_assembly = run(client, create_route_operation(
        node_product["id"], position=20, name="Сборка узла",
        **production(workshop, cls="Сборка", grc="Сборочный участок", prof="Сборщик", setup="15", piece="45"),
    ))
    node_screws = run(client, create_route_operation(
        node_product["id"], position=30, kind="purchase", resource_product_id=materials["Винты"]["id"],
    ))
    node_paste = run(client, create_route_operation(
        node_product["id"], position=40, kind="purchase", resource_product_id=materials["Паста"]["id"],
    ))
    run(client, create_operation_input(node_pick["id"], node_screws["id"], quantity=Decimal("20"), unit_id=pieces["id"]))
    run(client, create_operation_input(node_assembly["id"], node_pick["id"], quantity=Decimal("1"), unit_id=pieces["id"]))
    run(client, create_operation_input(node_assembly["id"], node_paste["id"], quantity=Decimal("2"), unit_id=grams["id"]))

    computer_product = api.create_product(workshop["assembly_category"]["id"], "Игровой ПК", price="999999")
    pc_pick = run(client, create_route_operation(
        computer_product["id"], position=10, name="Комплектация ПК",
        **production(workshop, cls="Комплектация", grc="Склад", prof="Комплектовщик", setup="5", piece="10"),
    ))
    pc_assembly = run(client, create_route_operation(
        computer_product["id"], position=20, name="Сборка ПК",
        **production(workshop, cls="Сборка", grc="Сборочный участок", prof="Сборщик", setup="15", piece="30"),
    ))
    pc_test = run(client, create_route_operation(
        computer_product["id"], position=30, name="Тестирование",
        **production(workshop, cls="Тестирование", grc="Тестовый стенд", prof="Тестировщик",
                     qual="Старший", setup="20", piece="60"),
    ))
    pc_cable = run(client, create_route_operation(
        computer_product["id"], position=40, kind="purchase", resource_product_id=materials["Кабель"]["id"],
    ))
    run(client, create_operation_input(pc_assembly["id"], pc_pick["id"], quantity=Decimal("1"), unit_id=pieces["id"]))
    run(client, create_operation_input(pc_test["id"], pc_assembly["id"], quantity=Decimal("1"), unit_id=pieces["id"]))
    run(client, create_operation_input(pc_pick["id"], pc_cable["id"], quantity=Decimal("2"), unit_id=pieces["id"]))

    other_product = api.create_product(workshop["assembly_category"]["id"], "Прочее", price="5")
    node_version = make_version(workshop["app_client"], workshop["admin_headers"], node_product["id"])
    other_version = make_version(workshop["app_client"], workshop["admin_headers"], other_product["id"])
    pc_version = make_version(workshop["app_client"], workshop["admin_headers"], computer_product["id"], [
        make_item(node_version, pieces, "2", position=10),
        make_item(other_version, pieces, "1", position=20),
    ])

    run(client, set_profession_rate(
        workshop["professions"]["Комплектовщик"]["id"],
        workshop["qualifications"]["Специалист"]["id"], Decimal("300"),
    ))
    run(client, set_profession_rate(
        workshop["professions"]["Сборщик"]["id"],
        workshop["qualifications"]["Специалист"]["id"], Decimal("500"),
    ))
    run(client, set_profession_rate(
        workshop["professions"]["Тестировщик"]["id"],
        workshop["qualifications"]["Старший"]["id"], Decimal("700"),
    ))
    return {
        "client": client, "computer": computer_product, "computer_version": pc_version, "node": node_product,
        "other": other_product, "materials": materials,
        "operations": {
            "pc_pick": pc_pick, "pc_assembly": pc_assembly, "pc_test": pc_test, "pc_cable": pc_cable,
        },
    }


def items_by_name(result):
    return {item["product"]["name"]: item for item in result["items"]}


def test_sum_materials_aggregates_routes_of_all_nodes(computer):
    result = run(computer["client"], summarize_materials(
        computer["computer"]["id"], production_quantity=Decimal("2"),
    ))
    items = items_by_name(result)
    assert set(items) == {"Кабель", "Винты", "Паста"}
    # Корень (2 шт): кабель 2×2; узел (2×2=4 шт): винты 20×4, паста 2 г×4; «Прочее» без маршрута пропущено.
    assert Decimal(items["Кабель"]["quantity"]) == 4
    assert Decimal(items["Винты"]["quantity"]) == 80
    assert Decimal(items["Паста"]["quantity"]) == 8
    assert items["Паста"]["unit"]["short_name"] == "г"
    assert Decimal(items["Кабель"]["line_cost"]) == 400
    assert Decimal(items["Винты"]["line_cost"]) == 800
    assert Decimal(items["Паста"]["line_cost"]) == 400
    assert Decimal(result["total_cost"]) == 1600
    assert result["version_id"] == computer["computer_version"]["id"]
    assert [item["product"]["name"] for item in result["items"]] == ["Винты", "Кабель", "Паста"]


def test_sum_materials_version_selection_and_scale(computer):
    result = run(computer["client"], summarize_materials(
        computer["computer"]["id"], production_quantity=Decimal("1"),
        version_id=computer["computer_version"]["id"],
    ))
    assert Decimal(items_by_name(result)["Кабель"]["quantity"]) == 2
    assert Decimal(result["total_cost"]) == 800
    with pytest.raises(TreeError, match="не найдена"):
        run(computer["client"], summarize_materials(
            computer["computer"]["id"], production_quantity=Decimal("1"),
            version_id=computer["computer_version"]["id"] + 9999,
        ))
    with pytest.raises(TreeError, match="не найдено"):
        run(computer["client"], summarize_materials(999999, production_quantity=Decimal("1")))
    for bad in (Decimal("0"), Decimal("-1"), Decimal("NaN")):
        with pytest.raises(TreeError, match="положительным"):
            run(computer["client"], summarize_materials(
                computer["computer"]["id"], production_quantity=bad,
            ))


def test_sum_materials_requires_root_route(computer):
    with pytest.raises(TreeError, match="Маршрут для изделия"):
        run(computer["client"], summarize_materials(
            computer["other"]["id"], production_quantity=Decimal("1"),
        ))


def test_labor_groups_by_profession_qualification_grc(computer):
    result = run(computer["client"], summarize_labor(
        computer["computer"]["id"], production_quantity=Decimal("2"),
    ))
    groups = {
        (item["profession"]["name"], item["qualification"]["value"], item["grc"]["name"]): item
        for item in result["items"]
    }
    assert set(groups) == {
        ("Комплектовщик", "Специалист", "Склад"),
        ("Сборщик", "Специалист", "Сборочный участок"),
        ("Тестировщик", "Старший", "Тестовый стенд"),
    }
    # Корень: тестирование 20+60×2, сборка 15+30×2, комплектация 5+10×2; узел (4 шт): 15+45×4 и 10+20×4.
    assert Decimal(groups[("Тестировщик", "Старший", "Тестовый стенд")]["minutes"]) == 140
    assert Decimal(groups[("Сборщик", "Специалист", "Сборочный участок")]["minutes"]) == 270
    assert Decimal(groups[("Комплектовщик", "Специалист", "Склад")]["minutes"]) == 115
    assert Decimal(result["total_minutes"]) == 525
    assert Decimal(result["total_hours"]) == Decimal("8.75")
    assert all(item["hourly_rate"] for item in result["items"])


def test_labor_missing_rate_is_an_error(workshop):
    client = workshop["client"]
    product = workshop["api"].create_product(workshop["assembly_category"]["id"], "ПК без ставки", price="1")
    run(client, create_route_operation(
        product["id"], position=10, name="Упаковка",
        **production(workshop, cls="Сборка", grc="Склад", prof="Упаковщик", setup="5", piece="5"),
    ))
    with pytest.raises(TreeError, match="Не задана ставка для профессии «Упаковщик», квалификации «Специалист»"):
        run(client, summarize_labor(product["id"], production_quantity=Decimal("1")))
    with pytest.raises(TreeError, match="Не задана ставка"):
        run(client, calculate_cost(product["id"], production_quantity=Decimal("1")))
    # Материалов нет, труд не нужен — SUM_MR работает.
    assert run(client, summarize_materials(product["id"], production_quantity=Decimal("1")))["items"] == []


def test_operation_materials_walks_input_graph(computer):
    client = computer["client"]
    operations = computer["operations"]
    # Цепочка тестирование → сборка → комплектация → кабель(×2), pQ=2 ⇒ 4.
    result = run(client, operation_materials(operations["pc_test"]["id"], production_quantity=Decimal("2")))
    assert len(result["items"]) == 1
    item = result["items"][0]
    assert item["product"]["name"] == "Кабель"
    assert Decimal(item["quantity"]) == 4
    assert item["unit"]["short_name"] == "шт"
    # Непосредственно от комплектации, pQ=3 ⇒ 6.
    result = run(client, operation_materials(operations["pc_pick"]["id"], production_quantity=Decimal("3")))
    assert Decimal(result["items"][0]["quantity"]) == 6
    # Закупная позиция возвращает сама себя с количеством pQ.
    result = run(client, operation_materials(operations["pc_cable"]["id"], production_quantity=Decimal("4")))
    assert Decimal(result["items"][0]["quantity"]) == 4
    assert result["items"][0]["unit"] is None
    with pytest.raises(TreeError, match="не найдена"):
        run(client, operation_materials(999999, production_quantity=Decimal("1")))


def test_operation_materials_fractional_norms_accumulate(computer, workshop):
    """Нормы накапливаются произведением quantity/for_quantity по цепочкам."""
    client, api = workshop["client"], workshop["api"]
    pieces = workshop["pieces"]
    product = api.create_product(workshop["assembly_category"]["id"], "Дробные нормы", price="1")
    first = run(client, create_route_operation(
        product["id"], position=10, **production(workshop, cls="Сборка", grc="Склад", prof="Сборщик", setup="1", piece="1"),
    ))
    second = run(client, create_route_operation(
        product["id"], position=20, **production(workshop, cls="Комплектация", grc="Склад", prof="Комплектовщик", setup="1", piece="1"),
    ))
    purchase = run(client, create_route_operation(
        product["id"], position=30, kind="purchase", resource_product_id=computer["materials"]["Винты"]["id"],
    ))
    run(client, create_operation_input(first["id"], second["id"], quantity=Decimal("1"), for_quantity=Decimal("3"), unit_id=pieces["id"]))
    run(client, create_operation_input(second["id"], purchase["id"], quantity=Decimal("5"), unit_id=pieces["id"]))
    # first: 1/3 × 5 = 5/3 на единицу; pQ=3 ⇒ 5.
    result = run(client, operation_materials(first["id"], production_quantity=Decimal("3")))
    assert Decimal(result["items"][0]["quantity"]) == 5


def test_costing_combines_materials_and_labor(computer):
    result = run(computer["client"], calculate_cost(
        computer["computer"]["id"], production_quantity=Decimal("2"),
    ))
    assert Decimal(result["materials"]["total_cost"]) == Decimal("1600.00")
    labor = {
        (item["profession"]["name"], item["qualification"]["value"]): item
        for item in result["labor"]["items"]
    }
    assert Decimal(labor[("Тестировщик", "Старший")]["line_cost"]) == Decimal("1633.33")
    assert Decimal(labor[("Сборщик", "Специалист")]["line_cost"]) == Decimal("2250.00")
    assert Decimal(labor[("Комплектовщик", "Специалист")]["line_cost"]) == Decimal("575.00")
    assert Decimal(result["labor"]["total_cost"]) == Decimal("4458.33")
    assert Decimal(result["total_cost"]) == Decimal("6058.33")


def test_unreferenced_purchase_positions_are_not_counted(workshop):
    """Закупная строка без ссылок из operation_inputs не учитывается в SUM_MR."""
    client, api = workshop["client"], workshop["api"]
    pieces = workshop["pieces"]
    product = api.create_product(workshop["assembly_category"]["id"], "Со свободной закупкой", price="1")
    final = run(client, create_route_operation(
        product["id"], position=10, **production(workshop, cls="Сборка", grc="Склад", prof="Сборщик", setup="1", piece="1"),
    ))
    counted = run(client, create_route_operation(
        product["id"], position=20, kind="purchase", resource_product_id=computer_material(workshop, "Винты")["id"],
    ))
    run(client, create_route_operation(
        product["id"], position=30, kind="purchase", resource_product_id=computer_material(workshop, "Кабель")["id"],
    ))
    run(client, create_operation_input(final["id"], counted["id"], quantity=Decimal("1"), unit_id=pieces["id"]))
    result = run(client, summarize_materials(product["id"], production_quantity=Decimal("1")))
    assert [item["product"]["name"] for item in result["items"]] == ["Винты"]
    run(client, set_profession_rate(
        workshop["professions"]["Сборщик"]["id"],
        workshop["qualifications"]["Специалист"]["id"], Decimal("500"),
    ))
    labor = run(client, summarize_labor(product["id"], production_quantity=Decimal("1")))
    assert Decimal(labor["total_minutes"]) == 2  # Тпз 1 + Тшт 1 на единицу, закупка труда не даёт


def computer_material(workshop, name):
    return workshop["materials"][name]


def test_unit_conflict_is_rejected(workshop):
    client, api = workshop["client"], workshop["api"]
    pieces, grams = workshop["pieces"], workshop["grams"]
    product = api.create_product(workshop["assembly_category"]["id"], "Конфликт единиц", price="1")
    first = run(client, create_route_operation(
        product["id"], position=10, **production(workshop, cls="Сборка", grc="Склад", prof="Сборщик", setup="1", piece="1"),
    ))
    second = run(client, create_route_operation(
        product["id"], position=20, **production(workshop, cls="Комплектация", grc="Склад", prof="Комплектовщик", setup="1", piece="1"),
    ))
    purchase = run(client, create_route_operation(
        product["id"], position=30, kind="purchase", resource_product_id=computer_material(workshop, "Паста")["id"],
    ))
    run(client, create_operation_input(first["id"], purchase["id"], quantity=Decimal("1"), unit_id=pieces["id"]))
    run(client, create_operation_input(second["id"], purchase["id"], quantity=Decimal("1"), unit_id=grams["id"]))
    with pytest.raises(TreeError, match="разные единицы измерения"):
        run(client, summarize_materials(product["id"], production_quantity=Decimal("1")))
