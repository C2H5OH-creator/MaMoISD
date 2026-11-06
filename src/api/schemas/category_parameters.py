from pydantic import BaseModel, Field, model_validator

from src.api.schemas.common import NumericValue
from src.api.schemas.parameters import ParameterResponse


class CategoryParameterCreateRequest(BaseModel):
    parameter_id: int = Field(gt=0, examples=[1])
    priority: int = Field(default=0, ge=0, examples=[10])
    is_required: bool = Field(default=False, examples=[True])
    min_value: NumericValue | None = Field(default=None, examples=[1])
    max_value: NumericValue | None = Field(default=None, examples=[100])

    @model_validator(mode="after")
    def validate_bounds(self):
        if self.min_value is not None and self.max_value is not None:
            if self.min_value > self.max_value:
                raise ValueError("min_value не может быть больше max_value")
        return self


class CategoryParameterUpdateRequest(BaseModel):
    priority: int = Field(default=0, ge=0, examples=[10])
    is_required: bool = Field(default=False, examples=[True])
    min_value: NumericValue | None = Field(default=None, examples=[1])
    max_value: NumericValue | None = Field(default=None, examples=[100])

    @model_validator(mode="after")
    def validate_bounds(self):
        if self.min_value is not None and self.max_value is not None:
            if self.min_value > self.max_value:
                raise ValueError("min_value не может быть больше max_value")
        return self


class CategoryParameterResponse(BaseModel):
    id: int
    category_id: int
    parameter_id: int
    priority: int
    is_required: bool
    min_value: NumericValue | None
    max_value: NumericValue | None
    parameter: ParameterResponse | None = None


class ParameterCopyResponse(BaseModel):
    copied_count: int = Field(ge=0)
