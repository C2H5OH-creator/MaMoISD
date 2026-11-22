"""Схемы API маршрутной технологии: справочники, маршруты, типовые техпроцессы, расчёты."""
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.api.schemas.bom import BomCalculatedValue, BomProductResponse
from src.api.schemas.common import Money, NumericValue
from src.api.schemas.measurement_units import MeasurementUnitResponse

RouteOperationKind = Literal["production", "purchase"]

# Расчётные величины (Тшт типового техпроцесса, нормы с подстановкой параметров)
# могут быть точнее Numeric(18,6); в ответах их не ограничиваем.
CalculatedValue = Annotated[Decimal, Field(ge=0, allow_inf_nan=False)]
# Времена и нормы в запросах хранятся как Numeric(18,6) и неотрицательны.
TimeInput = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=6, allow_inf_nan=False)]


class _CodeNameValidator:
    @field_validator("code", "name")
    @classmethod
    def validate_not_blank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Обозначение и название не должны быть пустыми")
        return normalized


class DepartmentBaseRequest(_CodeNameValidator, BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64, examples=["PROD"])
    name: str = Field(min_length=1, max_length=255, examples=["Производство"])
    description: str | None = Field(default=None, max_length=1000)


class DepartmentCreateRequest(DepartmentBaseRequest):
    pass


class DepartmentUpdateRequest(DepartmentBaseRequest):
    pass


class DepartmentResponse(BaseModel):
    id: int
    code: str
    name: str
    description: str | None


class GrcBaseRequest(_CodeNameValidator, BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64, examples=["ASSY"])
    name: str = Field(min_length=1, max_length=255, examples=["Сборочный участок"])
    department_id: int | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, max_length=1000)


class GrcCreateRequest(GrcBaseRequest):
    pass


class GrcUpdateRequest(GrcBaseRequest):
    pass


class GrcResponse(BaseModel):
    id: int
    code: str
    name: str
    department_id: int | None
    description: str | None


class ProfessionBaseRequest(_CodeNameValidator, BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64, examples=["ASSEMBLER"])
    name: str = Field(min_length=1, max_length=255, examples=["Сборщик"])
    description: str | None = Field(default=None, max_length=1000)


class ProfessionCreateRequest(ProfessionBaseRequest):
    pass


class ProfessionUpdateRequest(ProfessionBaseRequest):
    pass


class ProfessionResponse(BaseModel):
    id: int
    code: str
    name: str
    description: str | None


class OperationClassBaseRequest(_CodeNameValidator, BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64, examples=["ASM"])
    name: str = Field(min_length=1, max_length=255, examples=["Сборка"])
    parent_id: int | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, max_length=1000)


class OperationClassCreateRequest(OperationClassBaseRequest):
    pass


class OperationClassUpdateRequest(OperationClassBaseRequest):
    pass


class OperationClassResponse(BaseModel):
    id: int
    code: str
    name: str
    parent_id: int | None
    description: str | None


class ProfessionRateSetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hourly_rate: Money = Field(examples=["450.00"])


class ProfessionRateResponse(BaseModel):
    profession_id: int
    profession_name: str
    qualification_id: int
    qualification: str
    hourly_rate: Money


class RouteOperationBaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: RouteOperationKind
    position: int = Field(ge=0, examples=[10])
    name: str | None = Field(default=None, min_length=1, max_length=255)
    operation_class_id: int | None = Field(default=None, gt=0)
    grc_id: int | None = Field(default=None, gt=0)
    profession_id: int | None = Field(default=None, gt=0)
    qualification_id: int | None = Field(default=None, gt=0)
    setup_time: TimeInput | None = None
    piece_time: TimeInput | None = None
    lead_time: TimeInput | None = None
    resource_product_id: int | None = Field(default=None, gt=0)
    service_product_id: int | None = Field(default=None, gt=0)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Название операции не должно быть пустым")
        return value.strip() if value is not None else None

    @model_validator(mode="after")
    def validate_kind_fields(self):
        production_fields = {
            "класс операции": self.operation_class_id,
            "ГРЦ": self.grc_id,
            "профессия": self.profession_id,
            "квалификация": self.qualification_id,
            "Тпз": self.setup_time,
            "Тшт": self.piece_time,
        }
        if self.kind == "production":
            missing = [label for label, value in production_fields.items() if value is None]
            if missing:
                raise ValueError("Для производственной операции обязательны: " + ", ".join(missing))
            if self.lead_time is not None:
                raise ValueError("Топер задаётся только для закупной позиции")
            if self.resource_product_id is not None:
                raise ValueError("Производственная операция не может ссылаться на закупное изделие")
        else:
            if self.resource_product_id is None:
                raise ValueError("Для закупной позиции обязательно ресурсное изделие")
            forbidden = [label for label, value in production_fields.items() if value is not None]
            if forbidden:
                raise ValueError("Закупная позиция не может иметь: " + ", ".join(forbidden))
        return self


class RouteOperationCreateRequest(RouteOperationBaseRequest):
    pass


class RouteOperationUpdateRequest(RouteOperationBaseRequest):
    pass


class RouteOperationResponse(BaseModel):
    # У операций типового техпроцесса, раскрытых в расчётах, идентификатор строковый (псевдо-ID).
    id: int | str
    product_id: int
    kind: RouteOperationKind
    position: int = Field(ge=0)
    name: str | None
    operation_class_id: int | None
    operation_class_name: str | None
    grc_id: int | None
    grc_name: str | None
    profession_id: int | None
    profession_name: str | None
    qualification_id: int | None
    qualification: str | None
    setup_time: CalculatedValue | None
    piece_time: CalculatedValue | None
    lead_time: CalculatedValue | None
    resource_product_id: int | None
    resource_product_name: str | None
    service_product_id: int | None = None
    service_product_name: str | None = None


class OperationInputCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    in_operation_id: int = Field(gt=0)
    quantity: NumericValue = Field(gt=0)
    for_quantity: NumericValue = Field(default=Decimal("1"), gt=0)
    unit_id: int = Field(gt=0)


class OperationInputResponse(BaseModel):
    id: int
    out_operation_id: int
    in_operation_id: int
    in_kind: RouteOperationKind
    in_position: int
    in_name: str | None
    in_resource_product_id: int | None
    in_resource_product_name: str | None
    quantity: NumericValue
    for_quantity: NumericValue
    unit_id: int
    unit_short_name: str


class OperationResourceCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: int = Field(gt=0)
    quantity: NumericValue = Field(default=Decimal("1"), gt=0)
    note: str | None = Field(default=None, min_length=1, max_length=1000)

    @field_validator("note")
    @classmethod
    def validate_note(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Примечание не должно быть пустым")
        return value.strip() if value is not None else None


class OperationResourceResponse(BaseModel):
    id: int
    route_operation_id: int
    product_id: int
    product_name: str
    quantity: NumericValue
    note: str | None


class TypicalProcessBaseRequest(_CodeNameValidator, BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64, examples=["TP-TEST"])
    name: str = Field(min_length=1, max_length=255, examples=["Типовое тестирование сборки"])
    description: str | None = Field(default=None, max_length=1000)


class TypicalProcessCreateRequest(TypicalProcessBaseRequest):
    pass


class TypicalProcessUpdateRequest(TypicalProcessBaseRequest):
    pass


class TypicalProcessResponse(BaseModel):
    id: int
    code: str
    name: str
    description: str | None


class TypicalProcessOperationBaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    position: int = Field(ge=0, examples=[10])
    operation_class_id: int = Field(gt=0)
    grc_id: int = Field(gt=0)
    profession_id: int = Field(gt=0)
    qualification_id: int = Field(gt=0)
    setup_time: TimeInput
    piece_time_base: TimeInput
    piece_time_coef: TimeInput = Field(default=Decimal("0"))
    piece_time_parameter_id: int | None = Field(default=None, gt=0)


class TypicalProcessOperationCreateRequest(TypicalProcessOperationBaseRequest):
    pass


class TypicalProcessOperationUpdateRequest(TypicalProcessOperationBaseRequest):
    pass


class TypicalProcessOperationResponse(BaseModel):
    id: int
    typical_process_id: int
    position: int = Field(ge=0)
    operation_class_id: int
    operation_class_name: str
    grc_id: int
    grc_name: str
    profession_id: int
    profession_name: str
    qualification_id: int
    qualification: str
    setup_time: CalculatedValue
    piece_time_base: CalculatedValue
    piece_time_coef: CalculatedValue
    piece_time_parameter_id: int | None
    piece_time_parameter_code: str | None


class TypicalProcessResourceBaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: int = Field(gt=0)
    unit_id: int = Field(gt=0)
    quantity_base: NumericValue = Field(gt=0)
    quantity_coef: NumericValue = Field(default=Decimal("0"), ge=0)
    parameter_id: int | None = Field(default=None, gt=0)


class TypicalProcessResourceCreateRequest(TypicalProcessResourceBaseRequest):
    pass


class TypicalProcessResourceUpdateRequest(TypicalProcessResourceBaseRequest):
    pass


class TypicalProcessResourceResponse(BaseModel):
    id: int
    tp_operation_id: int
    product_id: int
    product_name: str
    unit_id: int
    unit_short_name: str
    quantity_base: NumericValue
    quantity_coef: NumericValue
    parameter_id: int | None
    parameter_code: str | None


class ProductTypicalProcessRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    typical_process_id: int = Field(gt=0)


class TechnologyCalculationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    production_quantity: NumericValue = Field(default=Decimal("1"), gt=0)
    version_id: int | None = Field(default=None, gt=0)


class EntityReference(BaseModel):
    id: int
    name: str


class EnumerationValueReference(BaseModel):
    id: int
    value: str


class TechnologyRouteInputResponse(BaseModel):
    # Псевдо-ID входного ресурса типового техпроцесса строковый (например, "tp-resource-5").
    in_operation_id: int | str
    in_kind: RouteOperationKind
    in_position: int
    in_name: str | None
    in_resource_product_id: int | None
    in_resource_product_name: str | None
    quantity: CalculatedValue
    for_quantity: CalculatedValue
    unit_id: int
    unit_short_name: str


class TechnologyRouteOperationResponse(RouteOperationResponse):
    # У виртуальных операций типового техпроцесса, раскрытых в FIND_TM, часть
    # полей собственного маршрута отсутствует: они не хранятся в типовом ТП.
    product_id: int | None = None
    name: str | None = None
    lead_time: CalculatedValue | None = None
    resource_product_id: int | None = None
    resource_product_name: str | None = None
    inputs: list[TechnologyRouteInputResponse] = Field(default_factory=list)
    resources: list[OperationResourceResponse] = Field(default_factory=list)


class TechnologyRouteNodeResponse(BaseModel):
    level: int = Field(ge=0)
    path: list[int]
    version_path: list[int]
    product: EntityReference
    quantity: CalculatedValue
    is_leaf: bool
    has_route: bool
    note: str | None
    typical_process_id: int | None = None
    operations: list[TechnologyRouteOperationResponse] = Field(default_factory=list)


class TechnologyRouteResponse(BaseModel):
    product_id: int
    version_id: int | None
    production_quantity: CalculatedValue
    nodes: list[TechnologyRouteNodeResponse]


class TechnologyMaterialItemResponse(BaseModel):
    product: BomProductResponse
    unit: MeasurementUnitResponse | None
    quantity: CalculatedValue
    unit_price: BomCalculatedValue
    line_cost: BomCalculatedValue


class OperationMaterialsResponse(BaseModel):
    operation_id: int
    production_quantity: CalculatedValue
    items: list[TechnologyMaterialItemResponse]


class ProductMaterialsResponse(BaseModel):
    product_id: int
    version_id: int | None
    production_quantity: CalculatedValue
    items: list[TechnologyMaterialItemResponse]
    total_cost: BomCalculatedValue


class LaborItemResponse(BaseModel):
    profession: EntityReference
    qualification: EnumerationValueReference
    grc: EntityReference
    minutes: CalculatedValue
    hours: CalculatedValue
    hourly_rate: Money


class ProductLaborResponse(BaseModel):
    product_id: int
    version_id: int | None
    production_quantity: CalculatedValue
    items: list[LaborItemResponse]
    total_minutes: CalculatedValue
    total_hours: CalculatedValue


class MaterialsSectionResponse(BaseModel):
    items: list[TechnologyMaterialItemResponse]
    total_cost: BomCalculatedValue


class LaborSectionResponse(BaseModel):
    items: list[LaborItemResponse]
    total_cost: Money


class ProductCostingResponse(BaseModel):
    product_id: int
    version_id: int | None
    production_quantity: CalculatedValue
    materials: MaterialsSectionResponse
    labor: LaborSectionResponse
    total_cost: Money
