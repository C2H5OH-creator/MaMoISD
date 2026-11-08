from fastapi import APIRouter, Depends, Query, status

from src.api.auth import require_admin
from src.api.errors import _raise_tree_error
from src.api.schemas.orders import OrderCreateRequest, OrderPageResponse, OrderResponse, OrderSpecificationResponse
from src.db.errors import TreeError
from src.db.orders import create_order, get_order, get_order_specification, list_orders

orders_router = APIRouter(tags=['database-orders'])


@orders_router.post('/orders', response_model=OrderResponse, status_code=status.HTTP_201_CREATED,
                    dependencies=[Depends(require_admin)], summary='Создать заказ на сохранённый вариант')
async def create_order_endpoint(payload: OrderCreateRequest) -> dict[str, object]:
    try:
        return await create_order(**payload.model_dump())
    except TreeError as exc:
        _raise_tree_error(exc)


@orders_router.get('/orders', response_model=OrderPageResponse, summary='Получить страницу производственных заказов')
async def list_orders_endpoint(
    product_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict[str, object]:
    try:
        return await list_orders(product_id=product_id, limit=limit, offset=offset)
    except TreeError as exc:
        _raise_tree_error(exc)


@orders_router.get('/orders/{order_id}', response_model=OrderResponse, summary='Получить заказ')
async def get_order_endpoint(order_id: int) -> dict[str, object]:
    try:
        return await get_order(order_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@orders_router.get('/orders/{order_id}/specification', response_model=OrderSpecificationResponse,
                   summary='Получить воспроизводимую спецификацию заказа')
async def order_specification_endpoint(order_id: int) -> dict[str, object]:
    try:
        return await get_order_specification(order_id)
    except TreeError as exc:
        _raise_tree_error(exc)
