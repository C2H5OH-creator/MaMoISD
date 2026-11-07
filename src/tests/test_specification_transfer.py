"""План объединения характеристик: точность, конфликты и отсутствие записей."""

import asyncio
import json
import os
import subprocess
import sys
from decimal import Decimal

import pytest
from alembic import command
from sqlalchemy import event
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from src.db.audit_specifications import audit_specifications
from src.db.engine import build_database_url
from src.db.specification_transfer import _numeric, plan_specification_transfer
from src.tests.db_support import _query, _snapshot


@pytest.fixture(autouse=True)
def clean_database():
    # Чистые проверки планировщика не нуждаются в HTTP-клиенте и рабочей схеме.
    yield


def _spec(id=1, name="Частота", value="12.5", **kwargs):
    return {"id": id, "name": name, "normalized_name": name.strip(" ").lower(), "value": value, "enum_value_id": None, "unit_id": None, "custom_unit_full_name": None, "custom_unit_short_name": None, "normalized_unit_full_name": None, "normalized_unit_short_name": None, **kwargs}


def _parameter(id=1, name="Частота", kind="real", **kwargs):
    return {"id": id, "code": f"p{id}", "name": name, "normalized_name": name.strip(" ").lower(), "normalized_code": f"p{id}", "parameter_type": kind, "unit_id": None, "enum_id": None, **kwargs}


def _snapshot_data(specs=None, parameters=None):
    return {"specifications": specs if specs is not None else [_spec()], "parameters": parameters or [], "measurement_units": [], "enumeration_values": [], "products": [{"id": 1, "category_id": 2}], "product_specifications": [{"product_id": 1, "specification_id": 1}], "category_parameters": [], "product_parameter_values": []}


def _codes(report):
    return {issue["code"] for issue in report["issues"]}


@pytest.mark.parametrize("raw,integer,expected", [
    ("999999999999.999999", False, Decimal("999999999999.999999")),
    ("-999999999999.999999", False, Decimal("-999999999999.999999")),
    ("1.0000000", False, Decimal("1")), ("0E-1000000", False, Decimal(0)),
    ("2147483647", True, 2147483647), ("-2147483648", True, -2147483648),
    ("12.0", True, 12),
])
def test_numeric_conversion_preserves_exact_values(raw, integer, expected):
    assert _numeric(raw, integer) == expected


@pytest.mark.parametrize("raw,integer", [
    ("1.0000001", False), ("1e-1000000", False), ("1000000000000", False),
    ("999999999999.9999990000000000000000001", False),
    ("NaN", False), ("Infinity", False), ("не число", False),
    ("2147483648", True), ("1.1", True),
])
def test_numeric_conversion_rejects_loss_and_invalid_numbers(raw, integer):
    with pytest.raises(ValueError):
        _numeric(raw, integer)


def test_no_numeric_guess_for_text_without_unit():
    report = plan_specification_transfer(_snapshot_data())
    assert report["ready"]
    assert report["groups"][0]["target"]["parameter_type"] == "string"
    assert report["groups"][0]["values"][0]["val_str"] == "12.5"
    assert report["groups"][0]["assignments_to_create"] == [2]


def test_existing_parameter_is_reused_but_never_overwritten():
    snapshot = _snapshot_data(parameters=[_parameter()])
    snapshot["product_parameter_values"] = [{"product_id": 1, "parameter_id": 1, "val_real": Decimal("12.5"), "val_int": None, "val_str": None, "val_datetime": None, "enum_value_id": None}]
    assert plan_specification_transfer(snapshot)["ready"]
    snapshot["product_parameter_values"][0]["val_real"] = Decimal("13")
    assert "different_product_values" in _codes(plan_specification_transfer(snapshot))


def test_duplicate_names_require_explicit_target():
    report = plan_specification_transfer(_snapshot_data(parameters=[_parameter(), _parameter(id=2)]))
    assert _codes(report) == {"ambiguous_parameter"}
    assert report["issues"][0]["parameter_ids"] == [1, 2]


def test_two_legacy_values_of_one_product_cannot_overwrite_each_other():
    snapshot = _snapshot_data(specs=[_spec(), _spec(id=2, value="13")])
    snapshot["product_specifications"].append({"product_id": 1, "specification_id": 2})
    assert _codes(plan_specification_transfer(snapshot)) == {"different_product_values"}


def test_orphan_is_reported_even_when_conversion_is_possible():
    snapshot = _snapshot_data()
    snapshot["product_specifications"] = []
    assert _codes(plan_specification_transfer(snapshot)) == {"orphan_specification"}


def test_numeric_bounds_are_not_widened():
    snapshot = _snapshot_data(parameters=[_parameter()])
    snapshot["category_parameters"] = [{"category_id": 2, "parameter_id": 1, "min_value": Decimal(0), "max_value": Decimal(10)}]
    assert _codes(plan_specification_transfer(snapshot)) == {"outside_bounds"}


def test_enum_values_are_checked_through_nested_enumerations():
    snapshot = _snapshot_data(specs=[_spec(value=None, enum_value_id=20)], parameters=[_parameter(kind="enum", enum_id=1)])
    snapshot["enumeration_values"] = [{"id": 10, "enum_id": 1, "item_type": "enum", "value": None, "child_enum_id": 2}, {"id": 20, "enum_id": 2, "item_type": "value", "value": "AM5", "child_enum_id": None}]
    assert plan_specification_transfer(snapshot)["ready"]
    snapshot["enumeration_values"][0]["child_enum_id"] = 3
    assert _codes(plan_specification_transfer(snapshot)) == {"invalid_value"}


def test_enum_text_with_duplicate_labels_is_ambiguous():
    snapshot = _snapshot_data(specs=[_spec(value="AM5")], parameters=[_parameter(kind="enum", enum_id=1)])
    snapshot["enumeration_values"] = [{"id": 10, "enum_id": 1, "item_type": "enum", "value": None, "child_enum_id": 2}, {"id": 20, "enum_id": 2, "item_type": "value", "value": "AM5", "child_enum_id": None}, {"id": 30, "enum_id": 1, "item_type": "value", "value": "AM5", "child_enum_id": None}]
    assert _codes(plan_specification_transfer(snapshot)) == {"invalid_value"}


def test_datetime_timezone_is_not_silently_dropped():
    snapshot = _snapshot_data(specs=[_spec(value="2026-11-06T12:30:00+03:00")], parameters=[_parameter(kind="datetime")])
    assert _codes(plan_specification_transfer(snapshot)) == {"invalid_value"}
    snapshot["specifications"][0]["value"] = "2026-11-06T12:30:00"
    assert plan_specification_transfer(snapshot)["ready"]


@pytest.mark.parametrize("fraction,ready", [("1234567", False), ("1234560", True)])
def test_datetime_fraction_is_not_silently_truncated(fraction, ready):
    snapshot = _snapshot_data(
        specs=[_spec(value=f"2026-11-06T12:30:00.{fraction}")],
        parameters=[_parameter(kind="datetime")],
    )
    assert plan_specification_transfer(snapshot)["ready"] is ready


def test_custom_units_are_compared_case_sensitively_for_short_names():
    snapshot = _snapshot_data(specs=[_spec(custom_unit_full_name="милливатт", custom_unit_short_name="мВт", normalized_unit_full_name="милливатт", normalized_unit_short_name="мВт")])
    snapshot["measurement_units"] = [{"id": 1, "normalized_full_name": "мегаватт", "normalized_short_name": "МВт"}]
    report = plan_specification_transfer(snapshot)
    assert report["ready"]
    assert report["groups"][0]["target"]["unit_to_create"]["short_name"] == "мВт"
    snapshot["measurement_units"][0]["normalized_short_name"] = "мВт"
    assert _codes(plan_specification_transfer(snapshot)) == {"unit_conflict"}


def test_two_custom_units_with_same_short_name_cannot_be_created():
    snapshot = _snapshot_data(specs=[_spec(custom_unit_full_name="метр", custom_unit_short_name="м", normalized_unit_full_name="метр", normalized_unit_short_name="м"), _spec(id=2, name="Длина", custom_unit_full_name="минута", custom_unit_short_name="м", normalized_unit_full_name="минута", normalized_unit_short_name="м")])
    snapshot["product_specifications"].append({"product_id": 1, "specification_id": 2})
    assert "custom_unit_conflict" in _codes(plan_specification_transfer(snapshot))


def test_database_audit_and_cli_do_not_modify_data(migration_database):
    database, config = migration_database
    command.upgrade(config, "0004")
    for statement in [
        "INSERT INTO products(name,category_id,price,quantity) VALUES ('Товар',1,1,0)",
        "INSERT INTO specifications(name,value) VALUES ('Цвет','чёрный')",
        "INSERT INTO product_specifications VALUES (1,1)",
    ]:
        _query(database, statement)
    before = _snapshot(database)
    result = subprocess.run([sys.executable, "-m", "src.db.audit_specifications"], env={**os.environ, "POSTGRES_DB": database}, capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["ready"] and report["summary"]["specifications"] == 1
    assert report["groups"][0]["values"][0]["val_str"] == "чёрный"
    assert _snapshot(database) == before
    _query(database, "INSERT INTO specifications(name,value) VALUES ('Без товара','значение')")
    result = subprocess.run([sys.executable, "-m", "src.db.audit_specifications"], env={**os.environ, "POSTGRES_DB": database}, capture_output=True, text=True, timeout=15)
    assert result.returncode == 2, result.stderr
    assert _codes(json.loads(result.stdout)) == {"orphan_specification"}


def test_read_only_transaction_is_enforced_by_postgres(migration_database):
    database, config = migration_database
    command.upgrade(config, "0004")
    before = _snapshot(database)

    async def run():
        engine = create_async_engine(build_database_url(database))

        @event.listens_for(engine.sync_engine, "before_cursor_execute", retval=True)
        def inject_write(connection, cursor, statement, parameters, context, executemany):
            if "FROM specifications ORDER BY id" in statement:
                statement = "UPDATE catalog_write_guard SET revision=revision+1 WHERE id=1 RETURNING id"
            return statement, parameters

        try:
            with pytest.raises(DBAPIError) as error:
                await audit_specifications(engine)
            assert error.value.orig.sqlstate == "25006"
        finally:
            await engine.dispose()

    asyncio.run(run())
    assert _snapshot(database) == before


@pytest.mark.parametrize("revision", ["0002", "0005"])
def test_audit_rejects_other_schema_revision(migration_database, revision):
    database, config = migration_database
    command.upgrade(config, revision)
    before = _snapshot(database)
    result = subprocess.run([sys.executable, "-m", "src.db.audit_specifications"], env={**os.environ, "POSTGRES_DB": database}, capture_output=True, text=True, timeout=15)
    assert result.returncode == 1
    assert "0003 или 0004" in result.stderr
    assert result.stdout == ""
    assert _snapshot(database) == before
