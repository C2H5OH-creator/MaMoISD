from pydantic import BaseModel, Field, field_validator, model_validator


class CategoryCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=64, examples=["CPU"])
    name: str = Field(min_length=1, max_length=255, examples=["Процессоры"])
    parent_id: int | None = Field(default=None, gt=0, description="Если не указан, категория создаётся под корнем.")
    sort_order: int = Field(default=0, ge=0)
    quantity_unit_id: int | None = Field(default=None, gt=0)

    @field_validator("name", "code")
    @classmethod
    def validate_not_blank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Название и обозначение категории не должны быть пустыми")
        return normalized


class CategoryUpdateRequest(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=255)
    sort_order: int | None = Field(default=None, ge=0)
    quantity_unit_id: int | None = Field(default=None, gt=0)

    @field_validator("name", "code")
    @classmethod
    def validate_not_blank(cls, value: str | None) -> str:
        if value is None or not value.strip():
            raise ValueError("Название и обозначение категории не должны быть пустыми")
        return value.strip()

    @field_validator("sort_order")
    @classmethod
    def validate_sort_order(cls, value: int | None) -> int:
        if value is None:
            raise ValueError("Порядок категории не может быть null")
        return value

    @model_validator(mode="after")
    def validate_changes(self):
        if not self.model_fields_set:
            raise ValueError("Укажите хотя бы одно изменяемое поле")
        return self


class CategoryMoveRequest(BaseModel):
    new_parent_id: int = Field(gt=0, examples=[2])


class CategoryResponse(BaseModel):
    id: int
    code: str
    name: str
    parent_id: int | None
    sort_order: int
    quantity_unit_id: int | None
