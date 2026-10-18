from fastapi import APIRouter

from src.api.errors import _raise_tree_error
from src.api.schemas import ProductParameterSearchRequest, ProductWithParameterValuesResponse
from src.db import (
    TreeError,
    filter_products_by_parameters,
    list_products_by_category_with_parameters,
)

product_search_router = APIRouter(tags=["database-product-search"])


@product_search_router.get(
    "/categories/{category_id}/products-with-parameters",
    response_model=list[ProductWithParameterValuesResponse],
    summary="Получить изделия категории со значениями параметров",
)
async def list_products_by_category_with_parameters_endpoint(
    category_id: int,
) -> list[ProductWithParameterValuesResponse]:
    try:
        products = await list_products_by_category_with_parameters(category_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return [ProductWithParameterValuesResponse(**product) for product in products]


@product_search_router.post(
    "/categories/{category_id}/products/search",
    response_model=list[ProductWithParameterValuesResponse],
    summary="Отфильтровать изделия категории по параметрам",
)
async def filter_products_by_parameters_endpoint(
    category_id: int,
    payload: ProductParameterSearchRequest,
) -> list[ProductWithParameterValuesResponse]:
    filters = []
    for raw_filter in payload.filters:
        filters.append(
            {
                "parameter_id": raw_filter.parameter_id,
                "operator": raw_filter.operator,
                "val_real": raw_filter.val_real,
                "val_int": raw_filter.val_int,
                "val_str": raw_filter.val_str,
                "val_datetime": raw_filter.val_datetime,
                "enum_value_id": raw_filter.enum_value_id,
            }
        )
    try:
        products = await filter_products_by_parameters(
            category_id=category_id,
            filters=filters,
        )
    except TreeError as exc:
        _raise_tree_error(exc)
    return [ProductWithParameterValuesResponse(**product) for product in products]
