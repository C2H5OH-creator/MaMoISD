from pydantic import BaseModel, Field, field_validator, model_validator


class SpecificationPayload(BaseModel):
    specification_id: int | None = Field(
        default=None,
        gt=0,
        examples=[1],
        description="ID уже существующей спецификации из справочника.",
    )
    name: str | None = Field(
        default=None, min_length=1, max_length=255, examples=["socket"]
    )
    value: str | None = Field(
        default=None, min_length=1, max_length=1000, examples=["AM5"]
    )
    enum_value_id: int | None = Field(
        default=None,
        gt=0,
        examples=[1],
        description="ID значения классификатора, если характеристика использует перечисление.",
    )
    unit_id: int | None = Field(
        default=None,
        gt=0,
        examples=[1],
        description="ID единицы измерения из справочника.",
    )
    custom_unit_full_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=255,
        examples=["нанометры"],
    )
    custom_unit_short_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=50,
        examples=["нм"],
    )

    @field_validator("name", "value", "custom_unit_full_name", "custom_unit_short_name")
    @classmethod
    def validate_not_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Поле не должно быть пустым")
        return normalized

    @model_validator(mode="after")
    def validate_payload(self):
        if self.specification_id is not None:
            if (
                self.name is not None
                or self.value is not None
                or self.enum_value_id is not None
                or self.unit_id is not None
                or self.custom_unit_full_name is not None
                or self.custom_unit_short_name is not None
            ):
                raise ValueError(
                    "Нужно передавать либо specification_id, либо новую спецификацию"
                )
            return self

        if self.name is None:
            raise ValueError("Для новой спецификации нужно передать name")

        has_raw_value = self.value is not None
        has_enum_value = self.enum_value_id is not None

        if has_raw_value == has_enum_value:
            raise ValueError(
                "Для новой спецификации нужно передать либо value, либо enum_value_id"
            )

        has_unit_id = self.unit_id is not None
        has_custom_unit = (
            self.custom_unit_full_name is not None
            or self.custom_unit_short_name is not None
        )
        if has_enum_value and (has_unit_id or has_custom_unit):
            raise ValueError("Единицу измерения можно передавать только для value")
        if has_unit_id and has_custom_unit:
            raise ValueError(
                "Нужно передавать либо unit_id, либо кастомную единицу измерения"
            )
        if has_custom_unit and (
            self.custom_unit_full_name is None or self.custom_unit_short_name is None
        ):
            raise ValueError(
                "Для кастомной единицы нужно передать custom_unit_full_name и custom_unit_short_name"
            )
        return self


class SpecificationResponse(BaseModel):
    id: int
    name: str
    value: str | None
    enum_value_id: int | None
    unit_id: int | None
    custom_unit_full_name: str | None
    custom_unit_short_name: str | None
