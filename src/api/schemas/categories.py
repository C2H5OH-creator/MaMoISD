from pydantic import BaseModel, Field, field_validator


class CategoryCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255, examples=["Процессоры"])
    parent_id: int | None = Field(
        default=None,
        gt=0,
        description="Если не указан, категория будет создана под корнем.",
        examples=[1],
    )

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Имя категории не должно быть пустым")
        return normalized


class CategoryUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255, examples=["Серверные процессоры"])

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Имя категории не должно быть пустым")
        return normalized


class CategoryMoveRequest(BaseModel):
    new_parent_id: int = Field(gt=0, examples=[2])


class CategoryResponse(BaseModel):
    id: int
    name: str
    parent_id: int | None
