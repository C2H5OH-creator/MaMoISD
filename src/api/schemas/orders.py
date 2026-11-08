from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.api.schemas.bom import BomCalculateResponse, BomTreeItemResponse
from src.api.schemas.common import NumericValue


class OrderCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: int = Field(gt=0)
    variant_id: int = Field(gt=0)
    quantity: NumericValue = Field(gt=0)


class OrderResponse(OrderCreateRequest):
    id: int
    product_name: str
    variant_name: str
    created_at: datetime


class OrderPageResponse(BaseModel):
    items: list[OrderResponse]
    total: int
    limit: int
    offset: int


class OrderSpecificationResponse(BaseModel):
    order: OrderResponse
    configuration: dict[str, str]
    tree: list[BomTreeItemResponse]
    calculation: BomCalculateResponse
