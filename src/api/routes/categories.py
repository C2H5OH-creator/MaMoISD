from fastapi import APIRouter, Depends, status

from src.api.auth import require_admin
from src.api.errors import _raise_tree_error
from src.api.schemas import (
    CategoryCreateRequest,
    CategoryMoveRequest,
    CategoryResponse,
    CategoryUpdateRequest,
    MessageResponse,
)
from src.db import (
    TreeError,
    create_category,
    delete_category,
    get_category,
    list_categories,
    move_category,
    update_category,
)

categories_router = APIRouter(tags=["database-categories"])


@categories_router.post(
    "/categories",
    response_model=CategoryResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
    summary="Создать категорию",
)
async def create_category_endpoint(payload: CategoryCreateRequest) -> CategoryResponse:
    try:
        category = await create_category(**payload.model_dump())
    except TreeError as exc:
        _raise_tree_error(exc)
    return CategoryResponse(**category)


@categories_router.get(
    "/categories",
    response_model=list[CategoryResponse],
    summary="Получить список категорий",
)
async def list_categories_endpoint() -> list[CategoryResponse]:
    categories = await list_categories()
    return [CategoryResponse(**category) for category in categories]


@categories_router.get(
    "/categories/{category_id}",
    response_model=CategoryResponse,
    summary="Получить категорию",
)
async def get_category_endpoint(category_id: int) -> CategoryResponse:
    try:
        category = await get_category(category_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return CategoryResponse(**category)


@categories_router.patch(
    "/categories/{category_id}",
    response_model=CategoryResponse,
    dependencies=[Depends(require_admin)],
    summary="Изменить метаданные категории",
)
async def update_category_endpoint(
    category_id: int,
    payload: CategoryUpdateRequest,
) -> CategoryResponse:
    try:
        category = await update_category(category_id, changes=payload.model_dump(exclude_unset=True))
    except TreeError as exc:
        _raise_tree_error(exc)
    return CategoryResponse(**category)


@categories_router.patch(
    "/categories/{category_id}/move",
    response_model=CategoryResponse,
    dependencies=[Depends(require_admin)],
    summary="Переместить категорию",
)
async def move_category_endpoint(
    category_id: int,
    payload: CategoryMoveRequest,
) -> CategoryResponse:
    try:
        category = await move_category(category_id, payload.new_parent_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return CategoryResponse(**category)


@categories_router.delete(
    "/categories/{category_id}",
    response_model=MessageResponse,
    dependencies=[Depends(require_admin)],
    summary="Удалить категорию",
)
async def delete_category_endpoint(category_id: int) -> MessageResponse:
    try:
        await delete_category(category_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MessageResponse(message=f"Категория id={category_id} удалена")
