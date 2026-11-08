from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.api.schemas.common import NumericValue

ProductKind = Literal["material", "part", "component", "assembly", "complex", "service"]
ProductVersionStatus = Literal["draft", "approved"]


class ProductVersionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: int = Field(gt=0)
    base_version_id: int | None = Field(default=None, gt=0)


class ProductVersionResponse(BaseModel):
    id: int
    product_id: int
    version_number: int = Field(ge=1)
    status: ProductVersionStatus
    created_at: datetime
    approved_at: datetime | None
    base_version_id: int | None


class BomItemBaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    component_version_id: int = Field(gt=0)
    quantity: NumericValue = Field(gt=0)
    for_quantity: NumericValue = Field(default=Decimal("1"), gt=0)
    unit_id: int = Field(gt=0)
    position: int = Field(default=0, ge=0)
    is_base: bool = False


class BomItemCreateRequest(BomItemBaseRequest):
    parent_version_id: int = Field(gt=0)


class BomItemUpdateRequest(BomItemBaseRequest):
    pass


class BomItemResponse(BaseModel):
    id: int
    parent_version_id: int
    component_version_id: int
    quantity: NumericValue
    for_quantity: NumericValue
    unit_id: int
    position: int = Field(ge=0)
    is_base: bool


class BomItemSnapshot(BomItemBaseRequest):
    """Содержимое позиции до или после операции, без идентификатора строки."""


class AddBomOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["add"]
    after: BomItemSnapshot


class RemoveBomOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["remove"]
    before: BomItemSnapshot


class ReplaceBomOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["replace"]
    before: BomItemSnapshot
    after: BomItemSnapshot


class ChangeQuantityBomOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["change_quantity"]
    before: BomItemSnapshot
    after: BomItemSnapshot


BomOperation = Annotated[
    AddBomOperation | RemoveBomOperation | ReplaceBomOperation | ChangeQuantityBomOperation,
    Field(discriminator="operation"),
]


class SpecificationChangeCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_version_id: int = Field(gt=0)
    description: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    operations: list[BomOperation] = Field(min_length=1)

    @field_validator("description", "reason")
    @classmethod
    def validate_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Описание и причина изменения не должны быть пустыми")
        return value


class SpecificationChangeResponse(SpecificationChangeCreateRequest):
    id: int
    created_at: datetime
