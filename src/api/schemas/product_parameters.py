from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from src.api.schemas.common import Money, NumericValue
from src.api.schemas.parameters import ParameterResponse


class ProductParameterValueRequest(BaseModel):
    val_real: NumericValue | None = Field(default=None, examples=[3.5])
    val_int: int | None = Field(default=None, ge=-2147483648, le=2147483647, examples=[8])
    val_str: str | None = Field(
        default=None, min_length=1, max_length=1000, examples=["AM5"]
    )
    val_datetime: datetime | None = Field(default=None)
    enum_value_id: int | None = Field(default=None, gt=0, examples=[1])

    @field_validator("val_str")
    @classmethod
    def validate_val_str(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Строковое значение не должно быть пустым")
        return normalized

    @model_validator(mode="after")
    def validate_exactly_one_value(self):
        values_count = sum(
            value is not None
            for value in [
                self.val_real,
                self.val_int,
                self.val_str,
                self.val_datetime,
                self.enum_value_id,
            ]
        )
        if values_count != 1:
            raise ValueError("Нужно передать ровно одно значение параметра")
        return self


class ProductParameterValueResponse(BaseModel):
    id: int
    product_id: int
    parameter_id: int
    val_real: NumericValue | None
    val_int: int | None
    val_str: str | None
    val_datetime: datetime | None
    enum_value_id: int | None
    parameter: ParameterResponse | None = None


class ProductParameterFilter(BaseModel):
    parameter_id: int = Field(gt=0, examples=[1])
    operator: str = Field(default="eq", examples=["eq"])
    val_real: NumericValue | None = Field(default=None, examples=[3.5])
    val_int: int | None = Field(default=None, ge=-2147483648, le=2147483647, examples=[8])
    val_str: str | None = Field(
        default=None, min_length=1, max_length=1000, examples=["Ryzen"]
    )
    val_datetime: datetime | None = Field(default=None)
    enum_value_id: int | None = Field(default=None, gt=0, examples=[1])

    @field_validator("operator")
    @classmethod
    def validate_operator(cls, value: str) -> str:
        normalized = value.strip()
        if normalized not in {"eq", "contains", "gte", "lte"}:
            raise ValueError("operator должен быть eq, contains, gte или lte")
        return normalized

    @field_validator("val_str")
    @classmethod
    def validate_val_str(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Строковое значение не должно быть пустым")
        return normalized

    @model_validator(mode="after")
    def validate_exactly_one_value(self):
        values_count = sum(
            value is not None
            for value in [
                self.val_real,
                self.val_int,
                self.val_str,
                self.val_datetime,
                self.enum_value_id,
            ]
        )
        if values_count != 1:
            raise ValueError("В фильтре нужно передать ровно одно значение")
        return self


class ProductParameterSearchRequest(BaseModel):
    category_id: int | None = Field(default=None, gt=0)
    filters: list[ProductParameterFilter] = Field(default_factory=list)
    query: str | None = Field(default=None, max_length=255)
    min_price: Money | None = None
    max_price: Money | None = None
    in_stock_only: bool = False
    sort: Literal["default", "name-asc", "price-asc", "price-desc", "quantity-desc"] = "default"
    limit: int = Field(default=24, ge=1, le=100)
    offset: int = Field(default=0, ge=0)

    @field_validator("query")
    @classmethod
    def validate_query(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @model_validator(mode="after")
    def validate_price_range(self):
        if (
            self.min_price is not None
            and self.max_price is not None
            and self.min_price > self.max_price
        ):
            raise ValueError("Минимальная цена не может быть больше максимальной")
        return self
