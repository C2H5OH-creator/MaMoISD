from pydantic import BaseModel, Field, field_validator, model_validator


class ParameterBaseRequest(BaseModel):
    code: str = Field(min_length=1, max_length=255, examples=["tech_process"])
    name: str = Field(min_length=1, max_length=255, examples=["Техпроцесс"])
    description: str | None = Field(
        default=None,
        max_length=1000,
        examples=["Технологический процесс производства изделия"],
    )
    parameter_type: str = Field(examples=["integer"])
    unit_id: int | None = Field(default=None, gt=0, examples=[1])
    enum_id: int | None = Field(default=None, gt=0, examples=[1])

    @field_validator("code", "name", "parameter_type")
    @classmethod
    def validate_not_blank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Поле не должно быть пустым")
        return normalized

    @field_validator("parameter_type")
    @classmethod
    def validate_parameter_type(cls, value: str) -> str:
        normalized = value.strip()
        if normalized not in {"integer", "real", "string", "datetime", "enum"}:
            raise ValueError(
                "parameter_type должен быть integer, real, string, datetime или enum"
            )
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
        if self.parameter_type == "enum":
            if self.enum_id is None or self.unit_id is not None:
                raise ValueError(
                    "Для parameter_type=enum нужно передать только enum_id"
                )
            return self

        if self.enum_id is not None:
            raise ValueError("enum_id можно передавать только для parameter_type=enum")
        if self.parameter_type in {"string", "datetime"} and self.unit_id is not None:
            raise ValueError("unit_id можно передавать только для integer и real")
        return self


class ParameterCreateRequest(ParameterBaseRequest):
    pass


class ParameterUpdateRequest(ParameterBaseRequest):
    pass


class ParameterResponse(BaseModel):
    id: int
    code: str
    name: str
    description: str | None
    parameter_type: str
    unit_id: int | None
    enum_id: int | None
