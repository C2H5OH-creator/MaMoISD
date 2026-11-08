from pydantic import BaseModel, Field, field_validator

from src.api.schemas.bom import BomChangeReasonRequest, ProductVersionResponse
from src.api.schemas.products import ProductResponse


class ModificationCreateRequest(BomChangeReasonRequest):
    name: str = Field(min_length=1,max_length=255)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Название модификации не должно быть пустым")
        return value


class ModificationCreateResponse(BaseModel):
    product: ProductResponse
    version: ProductVersionResponse
