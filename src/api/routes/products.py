from fastapi import APIRouter, Depends, Query, status

from src.api.auth import require_admin
from src.api.errors import _raise_tree_error
from src.api.schemas import (
    MessageResponse,
    ProductCreateRequest,
    ProductMoveRequest,
    ProductPageResponse,
    ProductResponse,
    ProductStatusRequest,
    ProductUpdateRequest,
)
from src.db import (
    TreeError,
    create_product,
    delete_product,
    get_product,
    list_products,
    move_product,
    set_product_status,
    update_product,
)

products_router = APIRouter(tags=["database-products"])


@products_router.post(
    "/products",
    response_model=ProductResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
    summary="Создать комплектующее",
)
async def create_product_endpoint(payload: ProductCreateRequest) -> ProductResponse:
    try:
        product = await create_product(
            category_id=payload.category_id,
            product_kind=payload.product_kind,
            name=payload.name,
            price=payload.price,
            quantity=payload.quantity,
            description=payload.description,
            parameter_values=[value.model_dump() for value in payload.parameter_values],
        )
    except TreeError as exc:
        _raise_tree_error(exc)
    return ProductResponse(**product)


@products_router.get(
    "/products",
    response_model=ProductPageResponse,
    summary="Получить страницу комплектующих",
)
async def list_products_endpoint(
    limit: int = Query(default=24, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    sort: str = Query(default="default", pattern="^(default|name-asc|price-asc|price-desc|quantity-desc)$"),
) -> ProductPageResponse:
    products = await list_products(limit=limit, offset=offset, sort=sort)
    return ProductPageResponse(**products)


@products_router.get(
    "/products/{product_id}",
    response_model=ProductResponse,
    summary="Получить комплектующее",
)
async def get_product_endpoint(product_id: int) -> ProductResponse:
    try:
        product = await get_product(product_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return ProductResponse(**product)


@products_router.patch(
    "/products/{product_id}",
    response_model=ProductResponse,
    dependencies=[Depends(require_admin)],
    summary="Изменить комплектующее и его типизированные характеристики",
)
async def update_product_endpoint(
    product_id: int,
    payload: ProductUpdateRequest,
) -> ProductResponse:
    try:
        product = await update_product(
            product_id,
            product_kind=payload.product_kind,
            name=payload.name,
            price=payload.price,
            quantity=payload.quantity,
            description=payload.description,
            parameter_values=[value.model_dump() for value in payload.parameter_values],
        )
    except TreeError as exc:
        _raise_tree_error(exc)
    return ProductResponse(**product)


@products_router.patch(
    "/products/{product_id}/move",
    response_model=ProductResponse,
    dependencies=[Depends(require_admin)],
    summary="Переместить комплектующее в другую категорию",
)
async def move_product_endpoint(
    product_id: int,
    payload: ProductMoveRequest,
) -> ProductResponse:
    try:
        product = await move_product(product_id, payload.new_category_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return ProductResponse(**product)


@products_router.delete(
    "/products/{product_id}",
    response_model=MessageResponse,
    dependencies=[Depends(require_admin)],
    summary="Удалить комплектующее",
)
async def delete_product_endpoint(product_id: int) -> MessageResponse:
    try:
        await delete_product(product_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MessageResponse(message=f"Комплектующее id={product_id} удалено")


@products_router.patch(
    "/products/{product_id}/status",
    response_model=ProductResponse,
    dependencies=[Depends(require_admin)],
    summary="Активировать изделие с проверкой обязательных параметров или вернуть в черновик",
)
async def set_product_status_endpoint(product_id: int, payload: ProductStatusRequest) -> ProductResponse:
    try:
        product = await set_product_status(product_id, payload.status)
    except TreeError as exc:
        _raise_tree_error(exc)
    return ProductResponse(**product)
