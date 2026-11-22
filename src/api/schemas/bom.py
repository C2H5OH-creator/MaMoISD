from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.api.schemas.common import NumericValue
from src.api.schemas.measurement_units import MeasurementUnitResponse

ProductKind = Literal["material", "part", "component", "assembly", "complex", "service"]
ProductVersionStatus = Literal["draft", "approved"]


class BomChangeReasonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=2000)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Укажите причину изменения спецификации")
        return value


class ProductVersionResponse(BaseModel):
    id: int
    product_id: int
    version_number: int = Field(ge=1)
    status: ProductVersionStatus
    created_at: datetime
    approved_at: datetime | None
    base_version_id: int | None
    source_version_id: int | None


class BomItemBaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    component_version_id: int = Field(gt=0)
    quantity: NumericValue = Field(gt=0)
    for_quantity: NumericValue = Field(default=Decimal("1"), gt=0)
    unit_id: int = Field(gt=0)
    position: int = Field(default=0, ge=0)
    is_base: bool = False


class BomItemCreateRequest(BomItemBaseRequest, BomChangeReasonRequest):
    parent_version_id: int = Field(gt=0)


class BomItemUpdateRequest(BomItemBaseRequest, BomChangeReasonRequest):
    pass


class BomItemResponse(BaseModel):
    id: int
    parent_version_id: int
    component_version_id: int | None = None
    quantity: NumericValue
    for_quantity: NumericValue
    unit_id: int
    position: int = Field(ge=0)
    is_base: bool


class BomItemSnapshot(BomItemBaseRequest):
    """Содержимое позиции до или после операции, без идентификатора строки."""


class ProductVersionCreateRequest(BomChangeReasonRequest):
    product_id: int = Field(gt=0)
    base_version_id: int | None = Field(default=None, gt=0)
    items: list[BomItemSnapshot] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_unique_items(self):
        components = [item.component_version_id for item in self.items]
        positions = [item.position for item in self.items]
        if len(components) != len(set(components)) or len(positions) != len(set(positions)):
            raise ValueError("Компоненты и номера позиций в версии не должны повторяться")
        return self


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


class ApproveVersionOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["approve"]


class CloneVersionOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["clone"]
    source_version_id: int = Field(gt=0)


class ModificationOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["modification"]
    base_version_id: int = Field(gt=0)


class NoteChangeOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["note"]


class RegisterChangeRequest(BomChangeReasonRequest):
    description: str = Field(min_length=1, max_length=2000)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Описание изменения не должно быть пустым")
        return value


BomOperation = Annotated[
    AddBomOperation | RemoveBomOperation | ReplaceBomOperation | ChangeQuantityBomOperation
    | ApproveVersionOperation | CloneVersionOperation | NoteChangeOperation | ModificationOperation,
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


# Результаты обхода могут быть точнее и больше исходных Numeric(18,6)/Money.
# Здесь нельзя ограничивать их шестью знаками или округлять суммы до копеек.
BomCalculatedValue = Annotated[Decimal, Field(ge=0, allow_inf_nan=False)]


class BomProductResponse(BaseModel):
    id: int
    name: str
    designation: str = Field(description="Техническое обозначение PRD-<id>; отдельного поля обозначения в каталоге нет")
    category_id: int
    product_kind: ProductKind


class BomTreeItemResponse(BomItemResponse):
    root_version_id: int
    level: int = Field(ge=1)
    path: list[int] = Field(description="Путь идентификаторов позиций от корня; уникален для каждого вхождения")
    version_path: list[int] = Field(description="Корневая версия и версии компонентов вдоль пути")
    product: BomProductResponse
    unit: MeasurementUnitResponse
    calculated_quantity: BomCalculatedValue
    unit_price: BomCalculatedValue
    line_cost: BomCalculatedValue
    is_leaf: bool
    from_route: bool = Field(default=False, description="Виртуальная строка: услуга маршрута, дополнившая расчёт; в версии не хранится")


class BomCalculateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    production_quantity: NumericValue = Field(default=Decimal("1"), gt=0)
    version_id: int | None = Field(default=None, gt=0)
    category_id: int | None = Field(default=None, gt=0)


class BomRequirementResponse(BaseModel):
    product: BomProductResponse
    component_version_ids: list[int]
    unit: MeasurementUnitResponse
    quantity: BomCalculatedValue
    unit_price: BomCalculatedValue
    line_cost: BomCalculatedValue
    is_stock_item: bool


class BomCalculateResponse(BaseModel):
    product_id: int
    version_id: int | None
    production_quantity: NumericValue
    category_id: int | None
    items: list[BomRequirementResponse]
    components_cost: BomCalculatedValue
    services_cost: BomCalculatedValue
    total_cost: BomCalculatedValue


class ProductChangeResponse(SpecificationChangeResponse):
    version_number: int
