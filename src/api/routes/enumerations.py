from fastapi import APIRouter, Depends, status

from src.api.auth import require_admin
from src.api.errors import _raise_tree_error
from src.api.schemas import (
    EnumerationCreateRequest,
    EnumerationDetailResponse,
    EnumerationResponse,
    EnumerationUpdateRequest,
    EnumerationValueCreateRequest,
    EnumerationValueResponse,
    EnumerationValueUpdateRequest,
    MessageResponse,
)
from src.db import (
    TreeError,
    create_enumeration,
    create_enumeration_value,
    delete_enumeration,
    delete_enumeration_value,
    get_enumeration,
    list_enumeration_values,
    list_enumerations,
    update_enumeration,
    update_enumeration_value,
)

enumerations_router = APIRouter(tags=["database-enumerations"])


@enumerations_router.get(
    "/enumerations",
    response_model=list[EnumerationResponse],
    summary="Получить список перечислений",
)
async def list_enumerations_endpoint() -> list[EnumerationResponse]:
    enumerations = await list_enumerations()
    return [EnumerationResponse(**enumeration) for enumeration in enumerations]


@enumerations_router.post(
    "/enumerations",
    response_model=EnumerationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
    summary="Создать перечисление",
)
async def create_enumeration_endpoint(
    payload: EnumerationCreateRequest,
) -> EnumerationResponse:
    try:
        enumeration = await create_enumeration(
            name=payload.name,
            description=payload.description,
        )
    except TreeError as exc:
        _raise_tree_error(exc)
    return EnumerationResponse(**enumeration)


@enumerations_router.get(
    "/enumerations/{enumeration_id}",
    response_model=EnumerationDetailResponse,
    summary="Получить перечисление с его значениями",
)
async def get_enumeration_endpoint(enumeration_id: int) -> EnumerationDetailResponse:
    try:
        enumeration = await get_enumeration(enumeration_id)
        values = await list_enumeration_values(enumeration_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return EnumerationDetailResponse(
        **enumeration,
        values=[EnumerationValueResponse(**value) for value in values],
    )


@enumerations_router.patch(
    "/enumerations/{enumeration_id}",
    response_model=EnumerationResponse,
    dependencies=[Depends(require_admin)],
    summary="Изменить перечисление",
)
async def update_enumeration_endpoint(
    enumeration_id: int,
    payload: EnumerationUpdateRequest,
) -> EnumerationResponse:
    try:
        enumeration = await update_enumeration(
            enumeration_id,
            name=payload.name,
            description=payload.description,
        )
    except TreeError as exc:
        _raise_tree_error(exc)
    return EnumerationResponse(**enumeration)


@enumerations_router.delete(
    "/enumerations/{enumeration_id}",
    response_model=MessageResponse,
    dependencies=[Depends(require_admin)],
    summary="Удалить перечисление",
)
async def delete_enumeration_endpoint(enumeration_id: int) -> MessageResponse:
    try:
        await delete_enumeration(enumeration_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MessageResponse(message=f"Перечисление id={enumeration_id} удалено")


@enumerations_router.get(
    "/enumerations/{enumeration_id}/values",
    response_model=list[EnumerationValueResponse],
    summary="Получить значения перечисления",
)
async def list_enumeration_values_endpoint(
    enumeration_id: int,
) -> list[EnumerationValueResponse]:
    try:
        values = await list_enumeration_values(enumeration_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return [EnumerationValueResponse(**value) for value in values]


@enumerations_router.post(
    "/enumerations/{enumeration_id}/values",
    response_model=EnumerationValueResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
    summary="Добавить значение в перечисление",
)
async def create_enumeration_value_endpoint(
    enumeration_id: int,
    payload: EnumerationValueCreateRequest,
) -> EnumerationValueResponse:
    try:
        enumeration_value = await create_enumeration_value(
            enum_id=enumeration_id,
            item_type=payload.item_type,
            value=payload.value,
            child_enum_id=payload.child_enum_id,
            priority=payload.priority,
            description=payload.description,
        )
    except TreeError as exc:
        _raise_tree_error(exc)
    return EnumerationValueResponse(**enumeration_value)


@enumerations_router.patch(
    "/enumeration-values/{value_id}",
    response_model=EnumerationValueResponse,
    dependencies=[Depends(require_admin)],
    summary="Изменить значение перечисления",
)
async def update_enumeration_value_endpoint(
    value_id: int,
    payload: EnumerationValueUpdateRequest,
) -> EnumerationValueResponse:
    try:
        enumeration_value = await update_enumeration_value(
            value_id,
            item_type=payload.item_type,
            value=payload.value,
            child_enum_id=payload.child_enum_id,
            priority=payload.priority,
            description=payload.description,
        )
    except TreeError as exc:
        _raise_tree_error(exc)
    return EnumerationValueResponse(**enumeration_value)


@enumerations_router.delete(
    "/enumeration-values/{value_id}",
    response_model=MessageResponse,
    dependencies=[Depends(require_admin)],
    summary="Удалить значение перечисления",
)
async def delete_enumeration_value_endpoint(value_id: int) -> MessageResponse:
    try:
        await delete_enumeration_value(value_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MessageResponse(message=f"Значение перечисления id={value_id} удалено")
