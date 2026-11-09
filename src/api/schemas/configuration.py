from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator, model_validator

from src.api.schemas.bom import BomCalculateResponse, BomTreeItemResponse
from src.api.schemas.common import NumericValue


class ConfigurationModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ConfigurationParameter(ConfigurationModel):
    code: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    name: str = Field(min_length=1,max_length=255)
    type: Literal['enum','string','integer','real']
    values: list[str] = Field(default_factory=list,max_length=64)
    minimum: NumericValue | None = None
    maximum: NumericValue | None = None

    @field_serializer('minimum','maximum')
    def serialize_bound(self,value):
        if value is None:
            return None
        return format(value.to_integral_value() if self.type == 'integer' else value,'f')

    @model_validator(mode='after')
    def validate_definition(self):
        if not self.name.strip() or any(not value.strip() or len(value)>255 for value in self.values):
            raise ValueError('Название и допустимые значения параметра не должны быть пустыми')
        if len(self.values)!=len(set(self.values)):
            raise ValueError('Допустимые значения параметра не должны повторяться')
        if self.type=='enum' and not self.values:
            raise ValueError('Для перечисления нужны допустимые значения')
        if self.type not in {'integer','real'} and (self.minimum is not None or self.maximum is not None):
            raise ValueError('Диапазон задаётся только для числового параметра')
        if self.minimum is not None and self.maximum is not None and self.minimum>self.maximum:
            raise ValueError('Минимум не должен превышать максимум')
        if self.type=='integer' and any(v is not None and v!=v.to_integral_value() for v in [self.minimum,self.maximum]):
            raise ValueError('Границы целого параметра должны быть целыми')
        return self


class ConfigurationCondition(ConfigurationModel):
    parameter: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    operator: Literal['eq','in','gte','lte']
    value: str | list[str]

    @model_validator(mode='after')
    def validate_operand(self):
        if (self.operator=='in') != isinstance(self.value,list):
            raise ValueError('Оператор in требует список, остальные операторы — строку')
        values=self.value if isinstance(self.value,list) else [self.value]
        if not values or len(values)>64 or any(not value or len(value)>255 for value in values):
            raise ValueError('Нужны непустые значения условия длиной до 255 символов')
        return self


class ConfigurationItemRule(ConfigurationModel):
    action: Literal['include','exclude']
    bom_item_id: int = Field(gt=0)
    when: list[ConfigurationCondition] = Field(default_factory=list,max_length=32)


class ConfigurationQuantityRule(ConfigurationModel):
    action: Literal['quantity']
    bom_item_id: int = Field(gt=0)
    when: list[ConfigurationCondition] = Field(default_factory=list,max_length=32)
    quantity: NumericValue = Field(gt=0)

    @field_serializer('quantity')
    def serialize_quantity(self,value):
        return format(value,'f')


class ConfigurationForbidRule(ConfigurationModel):
    action: Literal['forbid']
    when: list[ConfigurationCondition] = Field(max_length=32)
    message: str = Field(min_length=1,max_length=1000)


class ConfigurationRequireRule(ConfigurationModel):
    action: Literal['require']
    when: list[ConfigurationCondition] = Field(default_factory=list,max_length=32)
    requirements: list[ConfigurationCondition] = Field(min_length=1,max_length=32)
    message: str = Field(min_length=1,max_length=1000)


ConfigurationRule = Annotated[ConfigurationItemRule | ConfigurationQuantityRule | ConfigurationForbidRule | ConfigurationRequireRule,Field(discriminator='action')]


class ConfigurationTemplateCreateRequest(ConfigurationModel):
    name: str = Field(min_length=1,max_length=255)
    parameters: list[ConfigurationParameter] = Field(min_length=1,max_length=32)
    rules: list[ConfigurationRule] = Field(default_factory=list,max_length=128)

    @field_validator('name')
    @classmethod
    def normalize_name(cls,value):
        value=value.strip()
        if not value:
            raise ValueError('Название не должно быть пустым')
        return value

    @model_validator(mode='after')
    def validate_unique(self):
        codes=[parameter.code for parameter in self.parameters]
        targets=[(rule.action,rule.bom_item_id) for rule in self.rules if hasattr(rule,'bom_item_id') and rule.action != 'quantity']
        if len(codes)!=len(set(codes)) or len(targets)!=len(set(targets)):
            raise ValueError('Коды параметров и пары include/exclude/позиция не должны повторяться')
        return self


class ConfigurationTemplateResponse(ConfigurationTemplateCreateRequest):
    id: int
    product_version_id: int
    created_at: datetime


ConfigurationValue = Annotated[str,Field(min_length=1,max_length=255)]


class ConfigurationPreviewRequest(ConfigurationModel):
    configuration: dict[str,ConfigurationValue] = Field(max_length=32)
    production_quantity: NumericValue = Field(default=Decimal('1'),gt=0)


class ConfigurationVariantCreateRequest(ConfigurationModel):
    name: str = Field(min_length=1,max_length=255)
    configuration: dict[str,ConfigurationValue] = Field(max_length=32)

    _normalize_name = field_validator('name')(ConfigurationTemplateCreateRequest.normalize_name.__func__)


class ConfigurationVariantResponse(ConfigurationVariantCreateRequest):
    id: int
    template_id: int
    created_at: datetime


class ConfigurationViewResponse(BaseModel):
    template_id: int
    configuration: dict[str,str]
    tree: list[BomTreeItemResponse]
    calculation: BomCalculateResponse



class ConfigurationCalculateRequest(ConfigurationModel):
    production_quantity: NumericValue = Field(default=Decimal('1'),gt=0)
    category_id: int | None = Field(default=None,gt=0)
