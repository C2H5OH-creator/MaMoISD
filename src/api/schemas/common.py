from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field


class MessageResponse(BaseModel):
    status: str = Field(default="ok", examples=["ok"])
    message: str


class DatabaseInfoResponse(BaseModel):
    status: str
    database: str
    host: str
    port: str
    root_category_id: int
    categories_count: int
    products_count: int
    parameter_values_count: int


Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2, allow_inf_nan=False)]
NumericValue = Annotated[Decimal, Field(max_digits=18, decimal_places=6, allow_inf_nan=False)]
