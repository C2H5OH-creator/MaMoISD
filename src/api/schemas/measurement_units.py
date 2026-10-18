from pydantic import BaseModel, Field, field_validator


class MeasurementUnitBaseRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=255, examples=["нанометры"])
    short_name: str = Field(min_length=1, max_length=50, examples=["нм"])
    description: str | None = Field(
        default=None,
        max_length=1000,
        examples=["Единица измерения длины, равная одной миллиардной части метра"],
    )

    @field_validator("full_name", "short_name")
    @classmethod
    def validate_not_blank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Поле не должно быть пустым")
        return normalized

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class MeasurementUnitCreateRequest(MeasurementUnitBaseRequest):
    pass


class MeasurementUnitUpdateRequest(MeasurementUnitBaseRequest):
    pass


class MeasurementUnitResponse(BaseModel):
    id: int
    full_name: str
    short_name: str
    description: str | None
