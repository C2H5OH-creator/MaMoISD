from decimal import Decimal

from fastapi import APIRouter, Depends, status

from src.api.auth import require_admin
from src.api.errors import _raise_tree_error
from src.api.schemas import (
    CategoryParameterCreateRequest,
    CategoryParameterResponse,
    CategoryParameterUpdateRequest,
    MessageResponse,
    ParameterCopyResponse,
)
from src.db import (
    TreeError,
    assign_parameter_to_category,
    copy_category_parameters,
    copy_parameters_to_descendants,
    list_category_parameters,
    remove_parameter_from_category,
    update_category_parameter,
)

category_parameters_router = APIRouter(tags=["database-category-parameters"])


@category_parameters_router.get(
    "/categories/{category_id}/parameters",
    response_model=list[CategoryParameterResponse],
    summary="Получить параметры категории",
)
async def list_category_parameters_endpoint(
    category_id: int,
) -> list[CategoryParameterResponse]:
    try:
        parameters = await list_category_parameters(category_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return [CategoryParameterResponse(**parameter) for parameter in parameters]


@category_parameters_router.post(
    "/categories/{category_id}/parameters",
    response_model=CategoryParameterResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
    summary="Назначить параметр категории",
)
async def assign_parameter_to_category_endpoint(
    category_id: int,
    payload: CategoryParameterCreateRequest,
) -> CategoryParameterResponse:
    try:
        category_parameter = await assign_parameter_to_category(
            category_id=category_id,
            parameter_id=payload.parameter_id,
            priority=payload.priority,
            is_required=payload.is_required,
            min_value=Decimal(str(payload.min_value)) if payload.min_value is not None else None,
            max_value=Decimal(str(payload.max_value)) if payload.max_value is not None else None,
        )
    except TreeError as exc:
        _raise_tree_error(exc)
    return CategoryParameterResponse(**category_parameter)


@category_parameters_router.patch(
    "/category-parameters/{category_parameter_id}",
    response_model=CategoryParameterResponse,
    dependencies=[Depends(require_admin)],
    summary="Изменить назначение параметра категории",
)
async def update_category_parameter_endpoint(
    category_parameter_id: int,
    payload: CategoryParameterUpdateRequest,
) -> CategoryParameterResponse:
    try:
        category_parameter = await update_category_parameter(
            category_parameter_id,
            priority=payload.priority,
            is_required=payload.is_required,
            min_value=Decimal(str(payload.min_value)) if payload.min_value is not None else None,
            max_value=Decimal(str(payload.max_value)) if payload.max_value is not None else None,
        )
    except TreeError as exc:
        _raise_tree_error(exc)
    return CategoryParameterResponse(**category_parameter)


@category_parameters_router.delete(
    "/category-parameters/{category_parameter_id}",
    response_model=MessageResponse,
    dependencies=[Depends(require_admin)],
    summary="Удалить параметр из категории",
)
async def remove_parameter_from_category_endpoint(
    category_parameter_id: int,
) -> MessageResponse:
    try:
        await remove_parameter_from_category(category_parameter_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MessageResponse(message=f"Назначение параметра id={category_parameter_id} удалено")


@category_parameters_router.post(
    "/categories/{category_id}/parameters/copy-from-parent",
    response_model=list[CategoryParameterResponse],
    dependencies=[Depends(require_admin)],
    summary="Скопировать параметры родительской категории",
)
async def copy_category_parameters_endpoint(
    category_id: int,
) -> list[CategoryParameterResponse]:
    try:
        parameters = await copy_category_parameters(category_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return [CategoryParameterResponse(**parameter) for parameter in parameters]


@category_parameters_router.post(
    "/categories/{category_id}/parameters/copy-to-descendants",
    response_model=ParameterCopyResponse,
    dependencies=[Depends(require_admin)],
    summary="Добавить отсутствующие параметры всем потомкам категории",
)
async def copy_parameters_to_descendants_endpoint(category_id: int) -> ParameterCopyResponse:
    try:
        copied_count = await copy_parameters_to_descendants(category_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return ParameterCopyResponse(copied_count=copied_count)
