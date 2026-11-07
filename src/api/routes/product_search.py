from fastapi import APIRouter, Query

from src.api.errors import _raise_tree_error
from src.api.schemas import (
    ProductPageResponse,
    ProductParameterSearchRequest,
)
from src.db import (
    TreeError,
    filter_products_by_parameters,
    list_products_by_category_with_parameters,
)

product_search_router = APIRouter(tags=["database-product-search"])


def _search_payload(
    payload: ProductParameterSearchRequest,
    category_id: int | None = None,
) -> dict[str, object]:
    return {
        "category_id": category_id if category_id is not None else payload.category_id,
        "filters": [raw_filter.model_dump() for raw_filter in payload.filters],
        "query": payload.query,
        "min_price": payload.min_price,
        "max_price": payload.max_price,
        "in_stock_only": payload.in_stock_only,
        "sort": payload.sort,
        "limit": payload.limit,
        "offset": payload.offset,
    }


@product_search_router.get(
    "/categories/{category_id}/products-with-parameters",
    response_model=ProductPageResponse,
    summary="Получить страницу изделий категории со значениями параметров",
)
async def list_products_by_category_with_parameters_endpoint(
    category_id: int,
    limit: int = Query(default=24, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    sort: str = Query(default="default", pattern="^(default|name-asc|price-asc|price-desc|quantity-desc)$"),
) -> ProductPageResponse:
    try:
        products = await list_products_by_category_with_parameters(
            category_id,
            limit=limit,
            offset=offset,
            sort=sort,
        )
    except TreeError as exc:
        _raise_tree_error(exc)
    return ProductPageResponse(**products)


@product_search_router.post(
    "/products/search",
    response_model=ProductPageResponse,
    summary="Найти изделия с фильтрами, сортировкой и пагинацией",
)
async def search_products_endpoint(
    payload: ProductParameterSearchRequest,
) -> ProductPageResponse:
    try:
        products = await filter_products_by_parameters(**_search_payload(payload))
    except TreeError as exc:
        _raise_tree_error(exc)
    return ProductPageResponse(**products)


@product_search_router.post(
    "/categories/{category_id}/products/search",
    response_model=ProductPageResponse,
    summary="Отфильтровать изделия категории по параметрам",
)
async def filter_products_by_parameters_endpoint(
    category_id: int,
    payload: ProductParameterSearchRequest,
) -> ProductPageResponse:
    try:
        products = await filter_products_by_parameters(
            **_search_payload(payload, category_id=category_id),
        )
    except TreeError as exc:
        _raise_tree_error(exc)
    return ProductPageResponse(**products)
