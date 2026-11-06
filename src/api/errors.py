from fastapi import HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError

from src.db.errors import TreeError


async def database_error_handler(request, exc: DBAPIError) -> JSONResponse:
    cause = exc.orig.__cause__ or exc.orig
    code = getattr(cause, "sqlstate", None) or getattr(exc.orig, "sqlstate", None)
    constraint = getattr(cause, "constraint_name", "") or ""
    if code in {"40001", "40P01"}:
        return JSONResponse(status_code=409, content={"detail": "Конфликт параллельного изменения. Повторите операцию."})
    if code == "23514" and constraint.startswith("ck_mispris_"):
        message = getattr(cause, "message", "Операция нарушает целостность каталога")
    elif code == "23505":
        message = "Запись с таким именем, обозначением или значением уже существует"
    elif code == "23503":
        message = "Операция нарушает связь с другой записью: проверьте ссылки и использование данных"
    elif code in {"23514", "23502"} or (code and code.startswith("22")):
        message = "Данные нарушают допустимый тип, диапазон или обязательность полей"
    else:
        raise exc
    return JSONResponse(status_code=400, content={"detail": message})


def _raise_tree_error(exc: TreeError) -> None:
    detail = str(exc)
    lowered = detail.lower()
    if "не найден" in lowered:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail) from exc
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail) from exc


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
