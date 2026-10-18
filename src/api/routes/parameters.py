from fastapi import APIRouter, Depends, status

from src.api.auth import require_admin
from src.api.errors import _raise_tree_error
from src.api.schemas import (
    MessageResponse,
    ParameterCreateRequest,
    ParameterResponse,
    ParameterUpdateRequest,
)
from src.db import (
    TreeError,
    create_parameter,
    delete_parameter,
    get_parameter,
    list_parameters,
    update_parameter,
)

parameters_router = APIRouter(tags=["database-parameters"])


@parameters_router.get(
    "/parameters",
    response_model=list[ParameterResponse],
    summary="Получить список параметров",
)
async def list_parameters_endpoint() -> list[ParameterResponse]:
    parameters = await list_parameters()
    return [ParameterResponse(**parameter) for parameter in parameters]


@parameters_router.post(
    "/parameters",
    response_model=ParameterResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
    summary="Создать параметр",
)
async def create_parameter_endpoint(payload: ParameterCreateRequest) -> ParameterResponse:
    try:
        parameter = await create_parameter(
            code=payload.code,
            name=payload.name,
            description=payload.description,
            parameter_type=payload.parameter_type,
            unit_id=payload.unit_id,
            enum_id=payload.enum_id,
        )
    except TreeError as exc:
        _raise_tree_error(exc)
    return ParameterResponse(**parameter)


@parameters_router.get(
    "/parameters/{parameter_id}",
    response_model=ParameterResponse,
    summary="Получить параметр",
)
async def get_parameter_endpoint(parameter_id: int) -> ParameterResponse:
    try:
        parameter = await get_parameter(parameter_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return ParameterResponse(**parameter)


@parameters_router.patch(
    "/parameters/{parameter_id}",
    response_model=ParameterResponse,
    dependencies=[Depends(require_admin)],
    summary="Изменить параметр",
)
async def update_parameter_endpoint(
    parameter_id: int,
    payload: ParameterUpdateRequest,
) -> ParameterResponse:
    try:
        parameter = await update_parameter(
            parameter_id,
            code=payload.code,
            name=payload.name,
            description=payload.description,
            parameter_type=payload.parameter_type,
            unit_id=payload.unit_id,
            enum_id=payload.enum_id,
        )
    except TreeError as exc:
        _raise_tree_error(exc)
    return ParameterResponse(**parameter)


@parameters_router.delete(
    "/parameters/{parameter_id}",
    response_model=MessageResponse,
    dependencies=[Depends(require_admin)],
    summary="Удалить параметр",
)
async def delete_parameter_endpoint(parameter_id: int) -> MessageResponse:
    try:
        await delete_parameter(parameter_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MessageResponse(message=f"Параметр id={parameter_id} удален")
