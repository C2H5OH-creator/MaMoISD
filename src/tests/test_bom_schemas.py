"""Контракт первого этапа BOM; PostgreSQL не требуется."""
from decimal import Decimal

import pytest
from pydantic import ValidationError

from src.api.schemas.bom import BomItemCreateRequest, SpecificationChangeCreateRequest
from src.api.schemas.products import ProductCreateRequest, ProductUpdateRequest


@pytest.fixture(autouse=True)
def clean_database():
    yield


def test_bom_default_and_decimal_json():
    item = BomItemCreateRequest(
        parent_version_id=1, component_version_id=2, quantity="0.123456", unit_id=1, reason="Создание",
    )
    assert isinstance(item.for_quantity, Decimal)
    assert item.model_dump(mode="json")["quantity"] == "0.123456"
    assert item.model_dump(mode="json")["for_quantity"] == "1"


@pytest.mark.parametrize("field,value", [
    ("quantity", "-1"), ("quantity", "NaN"), ("quantity", "0"),
    ("for_quantity", "0"), ("for_quantity", "-1"), ("for_quantity", "Infinity"),
])
def test_bom_invalid_norm(field, value):
    payload = dict(parent_version_id=1, component_version_id=2, quantity="1", unit_id=1, reason="Создание")
    payload[field] = value
    with pytest.raises(ValidationError):
        BomItemCreateRequest(**payload)


def test_history_requires_structured_operations_and_nonblank_reason():
    snapshot = dict(component_version_id=2, quantity="2", unit_id=1)
    payload = dict(product_version_id=1, description=" Добавлен компонент ", reason="Сборка",
                   operations=[dict(operation="add", after=snapshot)])
    change = SpecificationChangeCreateRequest(**payload)
    assert change.description == "Добавлен компонент"
    assert change.model_dump(mode="json")["operations"][0]["after"]["quantity"] == "2"
    for fields in [dict(reason=" "), dict(description=" "), dict(operations=[]),
                   dict(operations=[dict(operation="unknown")]),
                   dict(operations=[dict(operation="replace", after=snapshot)])]:
        with pytest.raises(ValidationError):
            SpecificationChangeCreateRequest(**(payload | fields))


def test_product_kind_defaults_and_patch_omission():
    payload = dict(name="Изделие", price="1", quantity=0, description=None)
    assert ProductCreateRequest(category_id=1, **payload).product_kind == "component"
    patch = ProductUpdateRequest(**payload)
    assert "product_kind" not in patch.model_fields_set
    with pytest.raises(ValidationError):
        ProductUpdateRequest(**payload, product_kind=None)
    with pytest.raises(ValidationError):
        ProductCreateRequest(category_id=1, **payload, product_kind="unknown")
