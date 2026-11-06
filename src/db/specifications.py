from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.engine import get_session_factory
from src.db.errors import TreeError
from src.db.helpers import (
    _get_enumeration_value_row,
    _get_measurement_unit_row,
    _get_specification_row,
    _row_to_spec_dict,
)
from src.db.schema import specifications_table


async def _find_canonical_specification_id(
    session: AsyncSession,
    *,
    name: str,
    value: str | None = None,
    enum_value_id: int | None = None,
    unit_id: int | None = None,
    custom_unit_full_name: str | None = None,
    custom_unit_short_name: str | None = None,
) -> int | None:
    stmt = select(specifications_table.c.id).where(
        func.lower(func.btrim(specifications_table.c.name)) == name.strip().lower(),
    )
    if enum_value_id is not None:
        stmt = stmt.where(
            specifications_table.c.value.is_(None),
            specifications_table.c.enum_value_id == enum_value_id,
            specifications_table.c.unit_id.is_(None),
            specifications_table.c.custom_unit_full_name.is_(None),
            specifications_table.c.custom_unit_short_name.is_(None),
        )
    else:
        stmt = stmt.where(
            specifications_table.c.value == value,
            specifications_table.c.enum_value_id.is_(None),
            specifications_table.c.unit_id == unit_id
            if unit_id is not None
            else specifications_table.c.unit_id.is_(None),
            specifications_table.c.custom_unit_full_name == custom_unit_full_name
            if custom_unit_full_name is not None
            else specifications_table.c.custom_unit_full_name.is_(None),
            specifications_table.c.custom_unit_short_name == custom_unit_short_name
            if custom_unit_short_name is not None
            else specifications_table.c.custom_unit_short_name.is_(None),
        )
    return await session.scalar(stmt)


async def _get_or_create_canonical_specification(
    session: AsyncSession,
    *,
    name: str,
    value: str | None = None,
    enum_value_id: int | None = None,
    unit_id: int | None = None,
    custom_unit_full_name: str | None = None,
    custom_unit_short_name: str | None = None,
) -> dict[str, object]:
    canonical_id = await _find_canonical_specification_id(
        session,
        name=name,
        value=value,
        enum_value_id=enum_value_id,
        unit_id=unit_id,
        custom_unit_full_name=custom_unit_full_name,
        custom_unit_short_name=custom_unit_short_name,
    )
    if canonical_id is None:
        spec_values: dict[str, object] = {"name": name.strip()}
        if enum_value_id is not None:
            spec_values["enum_value_id"] = enum_value_id
        else:
            spec_values["value"] = value.strip() if value is not None else None
            if unit_id is not None:
                spec_values["unit_id"] = unit_id
            elif custom_unit_full_name is not None and custom_unit_short_name is not None:
                spec_values["custom_unit_full_name"] = custom_unit_full_name.strip()
                spec_values["custom_unit_short_name"] = custom_unit_short_name.strip()
        result = await session.execute(
            insert(specifications_table)
            .values(**spec_values)
            .returning(specifications_table)
        )
        row = result.mappings().one()
        return _row_to_spec_dict(row)

    row = await _get_specification_row(session, int(canonical_id))
    if row is None:
        raise RuntimeError("Canonical specification not found after lookup")
    return _row_to_spec_dict(row)


async def resolve_specification_references(
    session: AsyncSession,
    specifications: list[dict[str, object]],
) -> list[dict[str, object]]:
    resolved_specs: list[dict[str, object]] = []

    for raw_spec in specifications:
        specification_id = raw_spec.get("specification_id")
        if specification_id is not None:
            row = await _get_specification_row(session, int(specification_id))
            if row is None:
                raise TreeError(f"Спецификация с id={specification_id} не найдена")
            resolved_specs.append(
                await _get_or_create_canonical_specification(
                    session,
                    name=str(row["name"]),
                    value=str(row["value"]) if row["value"] is not None else None,
                    enum_value_id=(
                        int(row["enum_value_id"]) if row["enum_value_id"] is not None else None
                    ),
                    unit_id=int(row["unit_id"]) if row["unit_id"] is not None else None,
                    custom_unit_full_name=(
                        str(row["custom_unit_full_name"])
                        if row["custom_unit_full_name"] is not None
                        else None
                    ),
                    custom_unit_short_name=(
                        str(row["custom_unit_short_name"])
                        if row["custom_unit_short_name"] is not None
                        else None
                    ),
                )
            )
            continue

        enum_value_id = raw_spec.get("enum_value_id")
        if enum_value_id is not None:
            enum_value = await _get_enumeration_value_row(session, int(enum_value_id))
            if enum_value is None:
                raise TreeError(f"Значение перечисления с id={enum_value_id} не найдено")
            if enum_value["item_type"] != "value":
                raise TreeError(
                    f"Значение перечисления с id={enum_value_id} не является конечным значением"
                )
            resolved_specs.append(
                await _get_or_create_canonical_specification(
                    session,
                    name=str(raw_spec["name"]),
                    enum_value_id=int(enum_value_id),
                )
            )
            continue

        unit_id = raw_spec.get("unit_id")
        custom_unit_full_name = raw_spec.get("custom_unit_full_name")
        custom_unit_short_name = raw_spec.get("custom_unit_short_name")
        if unit_id is not None:
            unit = await _get_measurement_unit_row(session, int(unit_id))
            if unit is None:
                raise TreeError(f"Единица измерения с id={unit_id} не найдена")

        resolved_specs.append(
            await _get_or_create_canonical_specification(
                session,
                name=str(raw_spec["name"]),
                value=str(raw_spec["value"]),
                unit_id=int(unit_id) if unit_id is not None else None,
                custom_unit_full_name=(
                    str(custom_unit_full_name) if custom_unit_full_name is not None else None
                ),
                custom_unit_short_name=(
                    str(custom_unit_short_name) if custom_unit_short_name is not None else None
                ),
            )
        )

    unique_specs: dict[int, dict[str, object]] = {}
    for spec in resolved_specs:
        unique_specs[int(spec["id"])] = spec
    return list(unique_specs.values())


async def list_specifications() -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        result = await session.execute(
            select(specifications_table)
            .order_by(
                specifications_table.c.name,
                specifications_table.c.value,
                specifications_table.c.enum_value_id,
            )
        )
        return [_row_to_spec_dict(row) for row in result.mappings().all()]
