from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.api.schemas.bom import ProductKind
from src.api.schemas.common import Money
from src.api.schemas.product_parameters import (
    ProductParameterValueRequest,
    ProductParameterValueResponse,
)


class ProductParameterValueInput(ProductParameterValueRequest):
    parameter_id: int = Field(gt=0, examples=[1])


class ProductResponse(BaseModel):
    id: int
    name: str
    category_id: int
    price: Money
    product_kind: ProductKind
    status: Literal["draft", "active"]
    quantity: int
    description: str | None
    typical_process_id: int | None = None
    parameter_values: list[ProductParameterValueResponse] = Field(default_factory=list)


class ProductPageResponse(BaseModel):
    items: list[ProductResponse]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)


class ProductBaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255, examples=["AMD Ryzen 7 5700X"])
    price: Money = Field(examples=["14990.00"])
    quantity: int = Field(ge=0, examples=[7])
    description: str | None = Field(
        default=None,
        max_length=1000,
        examples=["8 ядер, 16 потоков"],
    )
    parameter_values: list[ProductParameterValueInput] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Имя комплектующего не должно быть пустым")
        return normalized

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @model_validator(mode="after")
    def validate_unique_parameters(self):
        parameter_ids = [value.parameter_id for value in self.parameter_values]
        if len(parameter_ids) != len(set(parameter_ids)):
            raise ValueError("Для одного параметра можно передать только одно значение")
        return self


class ProductCreateRequest(ProductBaseRequest):
    product_kind: ProductKind = "component"
    category_id: int = Field(gt=0, examples=[3])


class ProductUpdateRequest(ProductBaseRequest):
    product_kind: ProductKind | None = None

    @field_validator("product_kind")
    @classmethod
    def validate_kind(cls, value: ProductKind | None) -> ProductKind:
        if value is None:
            raise ValueError("Вид изделия не может быть null")
        return value


class ProductMoveRequest(BaseModel):
    new_category_id: int = Field(gt=0, examples=[4])


class ProductStatusRequest(BaseModel):
    status: Literal["draft", "active"]
