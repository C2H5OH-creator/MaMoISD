from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator


class EnumerationBaseRequest(BaseModel):
    name: str = Field(
        min_length=1, max_length=255, examples=["Форматы материнских плат"]
    )
    description: str | None = Field(
        default=None,
        max_length=1000,
        examples=["Допустимые форм-факторы материнских плат"],
    )

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Имя перечисления не должно быть пустым")
        return normalized

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class EnumerationCreateRequest(EnumerationBaseRequest):
    pass


class EnumerationUpdateRequest(EnumerationBaseRequest):
    pass


class EnumerationValueBaseRequest(BaseModel):
    item_type: str = Field(default="value", examples=["value"])
    value: str | None = Field(
        default=None, min_length=1, max_length=255, examples=["ATX"]
    )
    child_enum_id: int | None = Field(
        default=None,
        gt=0,
        examples=[2],
        description="ID вложенного перечисления, если элемент имеет тип enum.",
    )
    priority: int = Field(default=0, ge=0, examples=[10])
    description: str | None = Field(
        default=None,
        max_length=1000,
        examples=["Стандартный полноразмерный форм-фактор"],
    )

    @field_validator("item_type")
    @classmethod
    def validate_item_type(cls, value: str) -> str:
        normalized = value.strip()
        if normalized not in {"value", "enum"}:
            raise ValueError("item_type должен быть value или enum")
        return normalized

    @field_validator("value")
    @classmethod
    def validate_value(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Значение перечисления не должно быть пустым")
        return normalized

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @model_validator(mode="after")
    def validate_payload(self):
        if self.item_type == "value":
            if self.value is None or self.child_enum_id is not None:
                raise ValueError("Для item_type=value нужно передать только value")
            return self

        if self.value is not None or self.child_enum_id is None:
            raise ValueError("Для item_type=enum нужно передать только child_enum_id")
        return self


class EnumerationValueCreateRequest(EnumerationValueBaseRequest):
    pass


class EnumerationValueUpdateRequest(EnumerationValueBaseRequest):
    pass


class EnumerationResponse(BaseModel):
    id: int
    name: str
    description: str | None
    created_at: datetime
    updated_at: datetime


class EnumerationValueResponse(BaseModel):
    id: int
    enum_id: int
    item_type: str
    value: str | None
    child_enum_id: int | None
    child_name: str | None
    child_description: str | None
    priority: int
    description: str | None
    created_at: datetime
    updated_at: datetime


class EnumerationDetailResponse(EnumerationResponse):
    values: list[EnumerationValueResponse] = Field(default_factory=list)
