from typing import Literal

from pydantic import BaseModel, Field, field_validator

from src.api.schemas.common import Money
from src.api.schemas.specifications import SpecificationPayload, SpecificationResponse


class ProductResponse(BaseModel):
    id: int
    name: str
    category_id: int
    price: Money
    status: Literal["draft", "active"]
    quantity: int
    description: str | None
    specifications: list[SpecificationResponse]


class ProductBaseRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255, examples=["AMD Ryzen 7 5700X"])
    price: Money = Field(examples=["14990.00"])
    quantity: int = Field(ge=0, examples=[7])
    description: str | None = Field(
        default=None,
        max_length=1000,
        examples=["8 ядер, 16 потоков"],
    )
    specifications: list[SpecificationPayload] = Field(default_factory=list)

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


class ProductCreateRequest(ProductBaseRequest):
    category_id: int = Field(gt=0, examples=[3])


class ProductUpdateRequest(ProductBaseRequest):
    pass


class ProductMoveRequest(BaseModel):
    new_category_id: int = Field(gt=0, examples=[4])


class ProductStatusRequest(BaseModel):
    status: Literal["draft", "active"]
