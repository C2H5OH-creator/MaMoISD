from decimal import Decimal

from fastapi import HTTPException, status

from src.db.errors import TreeError


def _raise_tree_error(exc: TreeError) -> None:
    detail = str(exc)
    lowered = detail.lower()
    if "не найден" in lowered:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail) from exc
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail) from exc


def _to_decimal(value: float) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def _specs_payload(specifications) -> list[dict[str, object]]:
    payload: list[dict[str, object]] = []
    for spec in specifications:
        if spec.specification_id is not None:
            payload.append({"specification_id": spec.specification_id})
            continue
        item: dict[str, object] = {"name": spec.name}
        if spec.enum_value_id is not None:
            item["enum_value_id"] = spec.enum_value_id
        else:
            item["value"] = spec.value
            if spec.unit_id is not None:
                item["unit_id"] = spec.unit_id
            elif spec.custom_unit_full_name is not None and spec.custom_unit_short_name is not None:
                item["custom_unit_full_name"] = spec.custom_unit_full_name
                item["custom_unit_short_name"] = spec.custom_unit_short_name
        payload.append(item)
    return payload
