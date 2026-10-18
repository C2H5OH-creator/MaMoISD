from decimal import Decimal

from fastapi import APIRouter, Depends

from src.api.auth import require_admin
from src.api.errors import _raise_tree_error
from src.api.schemas import (
    MessageResponse,
    ProductParameterValueRequest,
    ProductParameterValueResponse,
)
from src.db import (
    TreeError,
    delete_product_parameter_value,
    list_product_parameter_values,
    set_product_parameter_value,
)

product_parameters_router = APIRouter(tags=["database-product-parameters"])


@product_parameters_router.get(
    "/products/{product_id}/parameters",
    response_model=list[ProductParameterValueResponse],
    summary="Получить значения параметров изделия",
)
async def list_product_parameter_values_endpoint(
    product_id: int,
) -> list[ProductParameterValueResponse]:
    try:
        values = await list_product_parameter_values(product_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return [ProductParameterValueResponse(**value) for value in values]


@product_parameters_router.put(
    "/products/{product_id}/parameters/{parameter_id}",
    response_model=ProductParameterValueResponse,
    dependencies=[Depends(require_admin)],
    summary="Записать значение параметра изделия",
)
async def set_product_parameter_value_endpoint(
    product_id: int,
    parameter_id: int,
    payload: ProductParameterValueRequest,
) -> ProductParameterValueResponse:
    try:
        value = await set_product_parameter_value(
            product_id=product_id,
            parameter_id=parameter_id,
            val_real=Decimal(str(payload.val_real)) if payload.val_real is not None else None,
            val_int=payload.val_int,
            val_str=payload.val_str,
            val_datetime=payload.val_datetime,
            enum_value_id=payload.enum_value_id,
        )
    except TreeError as exc:
        _raise_tree_error(exc)
    return ProductParameterValueResponse(**value)


@product_parameters_router.delete(
    "/products/{product_id}/parameters/{parameter_id}",
    response_model=MessageResponse,
    dependencies=[Depends(require_admin)],
    summary="Удалить значение параметра изделия",
)
async def delete_product_parameter_value_endpoint(
    product_id: int,
    parameter_id: int,
) -> MessageResponse:
    try:
        await delete_product_parameter_value(product_id, parameter_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MessageResponse(message=f"Значение параметра id={parameter_id} удалено у изделия id={product_id}")
