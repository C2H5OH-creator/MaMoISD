from fastapi import APIRouter, Depends, status

from src.api.auth import require_admin
from src.api.errors import _raise_tree_error
from src.api.schemas import (
    MeasurementUnitCreateRequest,
    MeasurementUnitResponse,
    MeasurementUnitUpdateRequest,
    MessageResponse,
)
from src.db import (
    TreeError,
    create_measurement_unit,
    delete_measurement_unit,
    get_measurement_unit,
    list_measurement_units,
    update_measurement_unit,
)

measurement_units_router = APIRouter(tags=["database-measurement-units"])


@measurement_units_router.get(
    "/measurement-units",
    response_model=list[MeasurementUnitResponse],
    summary="Справочник единиц измерения",
)
async def list_measurement_units_endpoint() -> list[MeasurementUnitResponse]:
    units = await list_measurement_units()
    return [MeasurementUnitResponse(**unit) for unit in units]


@measurement_units_router.post(
    "/measurement-units",
    response_model=MeasurementUnitResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
    summary="Создать единицу измерения",
)
async def create_measurement_unit_endpoint(
    payload: MeasurementUnitCreateRequest,
) -> MeasurementUnitResponse:
    try:
        unit = await create_measurement_unit(
            full_name=payload.full_name,
            short_name=payload.short_name,
            description=payload.description,
        )
    except TreeError as exc:
        _raise_tree_error(exc)
    return MeasurementUnitResponse(**unit)


@measurement_units_router.get(
    "/measurement-units/{unit_id}",
    response_model=MeasurementUnitResponse,
    summary="Получить единицу измерения",
)
async def get_measurement_unit_endpoint(unit_id: int) -> MeasurementUnitResponse:
    try:
        unit = await get_measurement_unit(unit_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MeasurementUnitResponse(**unit)


@measurement_units_router.patch(
    "/measurement-units/{unit_id}",
    response_model=MeasurementUnitResponse,
    dependencies=[Depends(require_admin)],
    summary="Изменить единицу измерения",
)
async def update_measurement_unit_endpoint(
    unit_id: int,
    payload: MeasurementUnitUpdateRequest,
) -> MeasurementUnitResponse:
    try:
        unit = await update_measurement_unit(
            unit_id,
            full_name=payload.full_name,
            short_name=payload.short_name,
            description=payload.description,
        )
    except TreeError as exc:
        _raise_tree_error(exc)
    return MeasurementUnitResponse(**unit)


@measurement_units_router.delete(
    "/measurement-units/{unit_id}",
    response_model=MessageResponse,
    dependencies=[Depends(require_admin)],
    summary="Удалить единицу измерения",
)
async def delete_measurement_unit_endpoint(unit_id: int) -> MessageResponse:
    try:
        await delete_measurement_unit(unit_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MessageResponse(message=f"Единица измерения id={unit_id} удалена")
