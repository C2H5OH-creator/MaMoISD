"""Маршрутная технология: справочники, маршруты изделий, типовые техпроцессы."""
from decimal import Decimal

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.engine import get_session_factory
from src.db.errors import TreeError
from src.db.products import get_product
from src.db.schema import (
    departments_table,
    enumeration_values_table,
    grcs_table,
    operation_classes_table,
    profession_rates_table,
    professions_table,
)

_CODE_TABLES = {
    "department": departments_table,
    "grc": grcs_table,
    "profession": professions_table,
    "operation_class": operation_classes_table,
}

_ENTITY_NAMES = {
    "department": "Подразделение",
    "grc": "ГРЦ",
    "profession": "Профессия",
    "operation_class": "Класс операции",
}


async def _get_row(session: AsyncSession, table, row_id: int):
    return (await session.execute(select(table).where(table.c.id == row_id))).mappings().first()


async def _code_taken(session: AsyncSession, table, code: str, exclude_id: int | None = None) -> bool:
    stmt = select(table.c.id).where(func.lower(func.btrim(table.c.code)) == code.strip().lower())
    if exclude_id is not None:
        stmt = stmt.where(table.c.id != exclude_id)
    return await session.scalar(stmt) is not None


async def _require_code_free(session: AsyncSession, kind: str, code: str, exclude_id: int | None = None) -> None:
    if await _code_taken(session, _CODE_TABLES[kind], code, exclude_id):
        raise TreeError(f"Нельзя сохранить {_ENTITY_NAMES[kind].lower()}: обозначение '{code}' уже используется")


async def _create_dictionary_row(
    kind: str,
    *,
    code: str,
    name: str,
    description: str | None,
    extra_values: dict[str, object] | None = None,
) -> dict[str, object]:
    table = _CODE_TABLES[kind]
    async with get_session_factory()() as session:
        await _require_code_free(session, kind, code)
        values: dict[str, object] = {"code": code.strip(), "name": name.strip()}
        if description:
            values["description"] = description.strip()
        if extra_values:
            values.update(extra_values)
        result = await session.execute(pg_insert(table).values(**values).returning(table))
        await session.commit()
        return dict(result.mappings().one())


async def _list_dictionary_rows(kind: str) -> list[dict[str, object]]:
    table = _CODE_TABLES[kind]
    async with get_session_factory()() as session:
        rows = (await session.execute(select(table).order_by(table.c.id))).mappings().all()
        return [dict(row) for row in rows]


async def _get_dictionary_row(kind: str, row_id: int) -> dict[str, object]:
    table = _CODE_TABLES[kind]
    async with get_session_factory()() as session:
        row = await _get_row(session, table, row_id)
        if row is None:
            raise TreeError(f"{_ENTITY_NAMES[kind]} с id={row_id} не найдено")
        return dict(row)


async def _update_dictionary_row(
    kind: str,
    row_id: int,
    *,
    code: str,
    name: str,
    description: str | None,
    extra_values: dict[str, object] | None = None,
) -> dict[str, object]:
    table = _CODE_TABLES[kind]
    async with get_session_factory()() as session:
        if await _get_row(session, table, row_id) is None:
            raise TreeError(f"Нельзя изменить {_ENTITY_NAMES[kind].lower()}: id={row_id} не найдено")
        await _require_code_free(session, kind, code, exclude_id=row_id)
        values: dict[str, object] = {"code": code.strip(), "name": name.strip(), "description": description.strip() if description else None}
        if extra_values:
            values.update(extra_values)
        result = await session.execute(update(table).where(table.c.id == row_id).values(**values).returning(table))
        await session.commit()
        return dict(result.mappings().one())


async def create_department(*, code: str, name: str, description: str | None = None) -> dict[str, object]:
    return await _create_dictionary_row("department", code=code, name=name, description=description)


async def list_departments() -> list[dict[str, object]]:
    return await _list_dictionary_rows("department")


async def get_department(department_id: int) -> dict[str, object]:
    return await _get_dictionary_row("department", department_id)


async def update_department(department_id: int, *, code: str, name: str, description: str | None = None) -> dict[str, object]:
    return await _update_dictionary_row("department", department_id, code=code, name=name, description=description)


async def delete_department(department_id: int) -> None:
    async with get_session_factory()() as session:
        if await _get_row(session, departments_table, department_id) is None:
            raise TreeError(f"Нельзя удалить подразделение: id={department_id} не найдено")
        used = await session.scalar(select(grcs_table.c.id).where(grcs_table.c.department_id == department_id))
        if used is not None:
            raise TreeError("Нельзя удалить подразделение: к нему привязаны ГРЦ")
        await session.execute(delete(departments_table).where(departments_table.c.id == department_id))
        await session.commit()


async def create_grc(
    *, code: str, name: str, description: str | None = None, department_id: int | None = None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        if department_id is not None and await _get_row(session, departments_table, department_id) is None:
            raise TreeError(f"Подразделение с id={department_id} не найдено")
    return await _create_dictionary_row(
        "grc", code=code, name=name, description=description,
        extra_values={"department_id": department_id},
    )


async def list_grcs() -> list[dict[str, object]]:
    return await _list_dictionary_rows("grc")


async def get_grc(grc_id: int) -> dict[str, object]:
    return await _get_dictionary_row("grc", grc_id)


async def update_grc(
    grc_id: int, *, code: str, name: str, description: str | None = None, department_id: int | None = None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        if department_id is not None and await _get_row(session, departments_table, department_id) is None:
            raise TreeError(f"Подразделение с id={department_id} не найдено")
    return await _update_dictionary_row(
        "grc", grc_id, code=code, name=name, description=description,
        extra_values={"department_id": department_id},
    )


async def delete_grc(grc_id: int) -> None:
    async with get_session_factory()() as session:
        if await _get_row(session, grcs_table, grc_id) is None:
            raise TreeError(f"Нельзя удалить ГРЦ: id={grc_id} не найдено")
        await session.execute(delete(grcs_table).where(grcs_table.c.id == grc_id))
        await session.commit()


async def create_profession(*, code: str, name: str, description: str | None = None) -> dict[str, object]:
    return await _create_dictionary_row("profession", code=code, name=name, description=description)


async def list_professions() -> list[dict[str, object]]:
    return await _list_dictionary_rows("profession")


async def get_profession(profession_id: int) -> dict[str, object]:
    return await _get_dictionary_row("profession", profession_id)


async def update_profession(profession_id: int, *, code: str, name: str, description: str | None = None) -> dict[str, object]:
    return await _update_dictionary_row("profession", profession_id, code=code, name=name, description=description)


async def delete_profession(profession_id: int) -> None:
    async with get_session_factory()() as session:
        if await _get_row(session, professions_table, profession_id) is None:
            raise TreeError(f"Нельзя удалить профессию: id={profession_id} не найдено")
        await session.execute(delete(professions_table).where(professions_table.c.id == profession_id))
        await session.commit()


async def set_profession_rate(profession_id: int, qualification_id: int, hourly_rate: Decimal) -> dict[str, object]:
    if hourly_rate < 0:
        raise TreeError("Ставка не может быть отрицательной")
    async with get_session_factory()() as session:
        profession = await _get_row(session, professions_table, profession_id)
        if profession is None:
            raise TreeError(f"Профессия с id={profession_id} не найдена")
        qualification = await _get_row(session, enumeration_values_table, qualification_id)
        if qualification is None:
            raise TreeError(f"Значение квалификации с id={qualification_id} не найдено")
        if qualification["item_type"] != "value":
            raise TreeError("Ставка задаётся только на конечное значение перечисления")
        result = await session.execute(
            pg_insert(profession_rates_table)
            .values(profession_id=profession_id, qualification_id=qualification_id, hourly_rate=hourly_rate)
            .on_conflict_do_update(
                index_elements=["profession_id", "qualification_id"],
                set_={"hourly_rate": hourly_rate},
            )
            .returning(profession_rates_table.c.hourly_rate)
        )
        await session.commit()
        return {
            "profession_id": profession_id,
            "profession_name": profession["name"],
            "qualification_id": qualification_id,
            "qualification": qualification["value"],
            "hourly_rate": result.scalar_one(),
        }


async def list_profession_rates(profession_id: int | None = None) -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        stmt = (
            select(
                profession_rates_table.c.profession_id,
                professions_table.c.name.label("profession_name"),
                profession_rates_table.c.qualification_id,
                enumeration_values_table.c.value.label("qualification"),
                profession_rates_table.c.hourly_rate,
            )
            .join(professions_table, professions_table.c.id == profession_rates_table.c.profession_id)
            .join(enumeration_values_table, enumeration_values_table.c.id == profession_rates_table.c.qualification_id)
            .order_by(profession_rates_table.c.profession_id, profession_rates_table.c.qualification_id)
        )
        if profession_id is not None:
            stmt = stmt.where(profession_rates_table.c.profession_id == profession_id)
        rows = (await session.execute(stmt)).mappings().all()
        return [dict(row) for row in rows]


async def delete_profession_rate(profession_id: int, qualification_id: int) -> None:
    async with get_session_factory()() as session:
        result = await session.execute(
            delete(profession_rates_table).where(
                profession_rates_table.c.profession_id == profession_id,
                profession_rates_table.c.qualification_id == qualification_id,
            )
        )
        await session.commit()
        if result.rowcount == 0:
            raise TreeError("Ставка для пары профессия/квалификация не найдена")


async def _class_has_ancestor(session: AsyncSession, class_id: int, ancestor_candidate: int) -> bool:
    current = ancestor_candidate
    visited: set[int] = set()
    while current is not None and current not in visited:
        if current == class_id:
            return True
        visited.add(current)
        current = await session.scalar(
            select(operation_classes_table.c.parent_id).where(operation_classes_table.c.id == current)
        )
    return False


async def create_operation_class(
    *, code: str, name: str, description: str | None = None, parent_id: int | None = None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        if parent_id is not None:
            parent = await _get_row(session, operation_classes_table, parent_id)
            if parent is None:
                raise TreeError(f"Класс операции с id={parent_id} не найден")
    return await _create_dictionary_row(
        "operation_class", code=code, name=name, description=description,
        extra_values={"parent_id": parent_id},
    )


async def list_operation_classes() -> list[dict[str, object]]:
    return await _list_dictionary_rows("operation_class")


async def get_operation_class(operation_class_id: int) -> dict[str, object]:
    return await _get_dictionary_row("operation_class", operation_class_id)


async def update_operation_class(
    operation_class_id: int, *, code: str, name: str, description: str | None = None, parent_id: int | None = None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        if await _get_row(session, operation_classes_table, operation_class_id) is None:
            raise TreeError(f"Нельзя изменить класс операции: id={operation_class_id} не найдено")
        if parent_id is not None:
            if await _get_row(session, operation_classes_table, parent_id) is None:
                raise TreeError(f"Класс операции с id={parent_id} не найден")
            if await _class_has_ancestor(session, operation_class_id, parent_id):
                raise TreeError("Перемещение класса операции создаёт цикл")
    return await _update_dictionary_row(
        "operation_class", operation_class_id, code=code, name=name, description=description,
        extra_values={"parent_id": parent_id},
    )


async def delete_operation_class(operation_class_id: int) -> None:
    async with get_session_factory()() as session:
        if await _get_row(session, operation_classes_table, operation_class_id) is None:
            raise TreeError(f"Нельзя удалить класс операции: id={operation_class_id} не найдено")
        child = await session.scalar(
            select(operation_classes_table.c.id).where(operation_classes_table.c.parent_id == operation_class_id)
        )
        if child is not None:
            raise TreeError("Нельзя удалить класс операции: у него есть подклассы")
        await session.execute(delete(operation_classes_table).where(operation_classes_table.c.id == operation_class_id))
        await session.commit()


# --- Маршрут изделия: операции, входные ресурсы, оснастка (0014) ---

from sqlalchemy import select as _select  # noqa: E402  (импорт выше используется справочниками)

from src.db.schema import (  # noqa: E402
    measurement_units_table,
    operation_inputs_table,
    operation_resources_table,
    products_table,
    route_operations_table,
)

_RESOURCE_PRODUCTS = products_table.alias("resource_products")
_SERVICE_PRODUCTS = products_table.alias("service_products")
_IN_OPERATIONS = route_operations_table.alias("in_operations")


def _route_operation_columns():
    return [
        route_operations_table.c.id,
        route_operations_table.c.product_id,
        route_operations_table.c.kind,
        route_operations_table.c.position,
        route_operations_table.c.name,
        route_operations_table.c.operation_class_id,
        operation_classes_table.c.name.label("operation_class_name"),
        route_operations_table.c.grc_id,
        grcs_table.c.name.label("grc_name"),
        route_operations_table.c.profession_id,
        professions_table.c.name.label("profession_name"),
        route_operations_table.c.qualification_id,
        enumeration_values_table.c.value.label("qualification"),
        route_operations_table.c.setup_time,
        route_operations_table.c.piece_time,
        route_operations_table.c.lead_time,
        route_operations_table.c.resource_product_id,
        _RESOURCE_PRODUCTS.c.name.label("resource_product_name"),
        route_operations_table.c.service_product_id,
        _SERVICE_PRODUCTS.c.name.label("service_product_name"),
    ]


def _route_operation_statement():
    return (
        _select(*_route_operation_columns())
        .select_from(route_operations_table)
        .outerjoin(operation_classes_table, operation_classes_table.c.id == route_operations_table.c.operation_class_id)
        .outerjoin(grcs_table, grcs_table.c.id == route_operations_table.c.grc_id)
        .outerjoin(professions_table, professions_table.c.id == route_operations_table.c.profession_id)
        .outerjoin(enumeration_values_table, enumeration_values_table.c.id == route_operations_table.c.qualification_id)
        .outerjoin(_RESOURCE_PRODUCTS, _RESOURCE_PRODUCTS.c.id == route_operations_table.c.resource_product_id)
        .outerjoin(_SERVICE_PRODUCTS, _SERVICE_PRODUCTS.c.id == route_operations_table.c.service_product_id)
    )


def _route_operation_dict(row) -> dict[str, object]:
    return dict(row)


async def _require_reference(session: AsyncSession, table, ref_id: int, entity_name: str) -> None:
    if await _get_row(session, table, ref_id) is None:
        raise TreeError(f"{entity_name} с id={ref_id} не найден")


async def _validate_route_operation_payload(
    session: AsyncSession,
    *,
    kind: str,
    position: int,
    operation_class_id: int | None,
    grc_id: int | None,
    profession_id: int | None,
    qualification_id: int | None,
    setup_time: Decimal | None,
    piece_time: Decimal | None,
    lead_time: Decimal | None,
    resource_product_id: int | None,
    service_product_id: int | None,
) -> None:
    if kind not in ("production", "purchase"):
        raise TreeError("Тип операции должен быть 'production' или 'purchase'")
    if position < 0:
        raise TreeError("Номер позиции не может быть отрицательным")
    for label, value in (("Тпз", setup_time), ("Тшт", piece_time), ("Топер", lead_time)):
        if value is not None and value < 0:
            raise TreeError(f"{label} не может быть отрицательным")
    if kind == "production":
        missing = []
        if operation_class_id is None:
            missing.append("класс операции")
        if grc_id is None:
            missing.append("ГРЦ")
        if profession_id is None:
            missing.append("профессия")
        if qualification_id is None:
            missing.append("квалификация")
        if setup_time is None:
            missing.append("Тпз")
        if piece_time is None:
            missing.append("Тшт")
        if missing:
            raise TreeError("Для производственной операции обязательны: " + ", ".join(missing))
        if resource_product_id is not None:
            raise TreeError("Производственная операция не может ссылаться на закупное изделие")
        if lead_time is not None:
            raise TreeError("Топер задаётся только для закупной позиции")
    else:
        if resource_product_id is None:
            raise TreeError("Для закупной позиции обязательно ресурсное изделие")
        forbidden = []
        if operation_class_id is not None:
            forbidden.append("класс операции")
        if grc_id is not None:
            forbidden.append("ГРЦ")
        if profession_id is not None:
            forbidden.append("профессия")
        if qualification_id is not None:
            forbidden.append("квалификация")
        if setup_time is not None:
            forbidden.append("Тпз")
        if piece_time is not None:
            forbidden.append("Тшт")
        if forbidden:
            raise TreeError("Закупная позиция не может иметь: " + ", ".join(forbidden))
    if operation_class_id is not None:
        await _require_reference(session, operation_classes_table, operation_class_id, "Класс операции")
    if grc_id is not None:
        await _require_reference(session, grcs_table, grc_id, "ГРЦ")
    if profession_id is not None:
        await _require_reference(session, professions_table, profession_id, "Профессия")
    if qualification_id is not None:
        qualification = await _get_row(session, enumeration_values_table, qualification_id)
        if qualification is None:
            raise TreeError(f"Значение квалификации с id={qualification_id} не найдено")
        if qualification["item_type"] != "value":
            raise TreeError("Квалификация должна быть конечным значением перечисления")
    if resource_product_id is not None:
        await _require_reference(session, products_table, resource_product_id, "Ресурсное изделие")
    if service_product_id is not None:
        await _require_reference(session, products_table, service_product_id, "Услуга")


async def _position_taken(session: AsyncSession, product_id: int, position: int, exclude_id: int | None = None) -> bool:
    stmt = _select(route_operations_table.c.id).where(
        route_operations_table.c.product_id == product_id,
        route_operations_table.c.position == position,
    )
    if exclude_id is not None:
        stmt = stmt.where(route_operations_table.c.id != exclude_id)
    return await session.scalar(stmt) is not None


async def create_route_operation(
    product_id: int,
    *,
    kind: str,
    position: int,
    name: str | None = None,
    operation_class_id: int | None = None,
    grc_id: int | None = None,
    profession_id: int | None = None,
    qualification_id: int | None = None,
    setup_time: Decimal | None = None,
    piece_time: Decimal | None = None,
    lead_time: Decimal | None = None,
    resource_product_id: int | None = None,
    service_product_id: int | None = None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        product = await _get_row(session, products_table, product_id)
        if product is None:
            raise TreeError(f"Изделие с id={product_id} не найдено")
        if product["typical_process_id"] is not None:
            raise TreeError("У изделия с типовым техпроцессом не может быть собственного маршрута")
        await _validate_route_operation_payload(
            session, kind=kind, position=position, operation_class_id=operation_class_id,
            grc_id=grc_id, profession_id=profession_id, qualification_id=qualification_id,
            setup_time=setup_time, piece_time=piece_time, lead_time=lead_time,
            resource_product_id=resource_product_id, service_product_id=service_product_id,
        )
        if resource_product_id is not None and resource_product_id == product_id:
            raise TreeError("Закупная позиция не может ссылаться на изделие своего же маршрута")
        if await _position_taken(session, product_id, position):
            raise TreeError(f"Позиция {position} в маршруте изделия уже занята")
        result = await session.execute(
            pg_insert(route_operations_table)
            .values(
                product_id=product_id, kind=kind, position=position,
                name=name.strip() if name else None,
                operation_class_id=operation_class_id, grc_id=grc_id,
                profession_id=profession_id, qualification_id=qualification_id,
                setup_time=setup_time, piece_time=piece_time, lead_time=lead_time,
                resource_product_id=resource_product_id, service_product_id=service_product_id,
            )
            .returning(route_operations_table.c.id)
        )
        operation_id = result.scalar_one()
        row = (await session.execute(
            _route_operation_statement().where(route_operations_table.c.id == operation_id)
        )).mappings().one()
        await session.commit()
        return _route_operation_dict(row)


async def list_route_operations(product_id: int) -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        rows = (await session.execute(
            _route_operation_statement()
            .where(route_operations_table.c.product_id == product_id)
            .order_by(route_operations_table.c.position, route_operations_table.c.id)
        )).mappings().all()
        return [_route_operation_dict(row) for row in rows]


async def get_route_operation(operation_id: int) -> dict[str, object]:
    async with get_session_factory()() as session:
        row = (await session.execute(
            _route_operation_statement().where(route_operations_table.c.id == operation_id)
        )).mappings().first()
        if row is None:
            raise TreeError(f"Операция маршрута с id={operation_id} не найдена")
        return _route_operation_dict(row)


async def update_route_operation(
    operation_id: int,
    *,
    kind: str,
    position: int,
    name: str | None = None,
    operation_class_id: int | None = None,
    grc_id: int | None = None,
    profession_id: int | None = None,
    qualification_id: int | None = None,
    setup_time: Decimal | None = None,
    piece_time: Decimal | None = None,
    lead_time: Decimal | None = None,
    resource_product_id: int | None = None,
    service_product_id: int | None = None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        current = await _get_row(session, route_operations_table, operation_id)
        if current is None:
            raise TreeError(f"Нельзя изменить операцию маршрута: id={operation_id} не найдено")
        await _validate_route_operation_payload(
            session, kind=kind, position=position, operation_class_id=operation_class_id,
            grc_id=grc_id, profession_id=profession_id, qualification_id=qualification_id,
            setup_time=setup_time, piece_time=piece_time, lead_time=lead_time,
            resource_product_id=resource_product_id, service_product_id=service_product_id,
        )
        if resource_product_id is not None and resource_product_id == current["product_id"]:
            raise TreeError("Закупная позиция не может ссылаться на изделие своего же маршрута")
        if await _position_taken(session, current["product_id"], position, exclude_id=operation_id):
            raise TreeError(f"Позиция {position} в маршруте изделия уже занята")
        await session.execute(
            update(route_operations_table).where(route_operations_table.c.id == operation_id).values(
                kind=kind, position=position, name=name.strip() if name else None,
                operation_class_id=operation_class_id, grc_id=grc_id,
                profession_id=profession_id, qualification_id=qualification_id,
                setup_time=setup_time, piece_time=piece_time, lead_time=lead_time,
                resource_product_id=resource_product_id, service_product_id=service_product_id,
            )
        )
        row = (await session.execute(
            _route_operation_statement().where(route_operations_table.c.id == operation_id)
        )).mappings().one()
        await session.commit()
        return _route_operation_dict(row)


async def delete_route_operation(operation_id: int) -> None:
    async with get_session_factory()() as session:
        if await _get_row(session, route_operations_table, operation_id) is None:
            raise TreeError(f"Нельзя удалить операцию маршрута: id={operation_id} не найдено")
        referenced = await session.scalar(
            _select(operation_inputs_table.c.id).where(
                operation_inputs_table.c.in_operation_id == operation_id
            )
        )
        if referenced is not None:
            raise TreeError("Нельзя удалить операцию: на неё ссылается входной ресурс другой операции")
        await session.execute(delete(route_operations_table).where(route_operations_table.c.id == operation_id))
        await session.commit()


async def _input_creates_cycle(session: AsyncSession, out_operation_id: int, in_operation_id: int) -> bool:
    frontier = {in_operation_id}
    visited = {in_operation_id}
    while frontier:
        rows = (await session.execute(
            _select(operation_inputs_table.c.in_operation_id).where(
                operation_inputs_table.c.out_operation_id.in_(frontier)
            )
        )).scalars().all()
        nxt = {row for row in rows if row not in visited}
        if out_operation_id in nxt:
            return True
        visited |= nxt
        frontier = nxt
    return False


async def create_operation_input(
    out_operation_id: int,
    in_operation_id: int,
    *,
    quantity: Decimal,
    for_quantity: Decimal = Decimal("1"),
    unit_id: int,
) -> dict[str, object]:
    if quantity <= 0:
        raise TreeError("Норма расхода входного ресурса должна быть положительной")
    if for_quantity <= 0:
        raise TreeError("«Для количества» должно быть положительным")
    async with get_session_factory()() as session:
        out_operation = await _get_row(session, route_operations_table, out_operation_id)
        if out_operation is None:
            raise TreeError(f"Операция маршрута с id={out_operation_id} не найдена")
        in_operation = await _get_row(session, route_operations_table, in_operation_id)
        if in_operation is None:
            raise TreeError(f"Операция маршрута с id={in_operation_id} не найдена")
        if out_operation_id == in_operation_id:
            raise TreeError("Операция не может быть входным ресурсом самой себя")
        if out_operation["product_id"] != in_operation["product_id"]:
            raise TreeError("Входной ресурс должен принадлежать маршруту того же изделия")
        if out_operation["kind"] != "production":
            raise TreeError("Потребляющая операция должна быть производственной")
        await _require_reference(session, measurement_units_table, unit_id, "Единица измерения")
        duplicate = await session.scalar(
            _select(operation_inputs_table.c.id).where(
                operation_inputs_table.c.out_operation_id == out_operation_id,
                operation_inputs_table.c.in_operation_id == in_operation_id,
            )
        )
        if duplicate is not None:
            raise TreeError("Такой входной ресурс уже задан для операции")
        if await _input_creates_cycle(session, out_operation_id, in_operation_id):
            raise TreeError("Входной ресурс создаёт цикл в маршруте")
        result = await session.execute(
            pg_insert(operation_inputs_table)
            .values(out_operation_id=out_operation_id, in_operation_id=in_operation_id,
                    quantity=quantity, for_quantity=for_quantity, unit_id=unit_id)
            .returning(operation_inputs_table.c.id)
        )
        input_id = result.scalar_one()
        row = (await session.execute(
            _operation_input_statement().where(operation_inputs_table.c.id == input_id)
        )).mappings().one()
        await session.commit()
        return dict(row)


def _operation_input_statement():
    return (
        _select(
            operation_inputs_table.c.id,
            operation_inputs_table.c.out_operation_id,
            operation_inputs_table.c.in_operation_id,
            _IN_OPERATIONS.c.kind.label("in_kind"),
            _IN_OPERATIONS.c.position.label("in_position"),
            _IN_OPERATIONS.c.name.label("in_name"),
            _IN_OPERATIONS.c.resource_product_id.label("in_resource_product_id"),
            _RESOURCE_PRODUCTS.c.name.label("in_resource_product_name"),
            operation_inputs_table.c.quantity,
            operation_inputs_table.c.for_quantity,
            operation_inputs_table.c.unit_id,
            measurement_units_table.c.short_name.label("unit_short_name"),
        )
        .select_from(operation_inputs_table)
        .join(_IN_OPERATIONS, _IN_OPERATIONS.c.id == operation_inputs_table.c.in_operation_id)
        .outerjoin(_RESOURCE_PRODUCTS, _RESOURCE_PRODUCTS.c.id == _IN_OPERATIONS.c.resource_product_id)
        .join(measurement_units_table, measurement_units_table.c.id == operation_inputs_table.c.unit_id)
    )


async def list_operation_inputs(out_operation_id: int) -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        if await _get_row(session, route_operations_table, out_operation_id) is None:
            raise TreeError(f"Операция маршрута с id={out_operation_id} не найдена")
        rows = (await session.execute(
            _operation_input_statement()
            .where(operation_inputs_table.c.out_operation_id == out_operation_id)
            .order_by(_IN_OPERATIONS.c.position, operation_inputs_table.c.id)
        )).mappings().all()
        return [dict(row) for row in rows]


async def delete_operation_input(input_id: int) -> None:
    async with get_session_factory()() as session:
        result = await session.execute(
            delete(operation_inputs_table).where(operation_inputs_table.c.id == input_id)
        )
        await session.commit()
        if result.rowcount == 0:
            raise TreeError(f"Входной ресурс с id={input_id} не найден")


async def create_operation_resource(
    route_operation_id: int,
    *,
    product_id: int,
    quantity: Decimal = Decimal("1"),
    note: str | None = None,
) -> dict[str, object]:
    if quantity <= 0:
        raise TreeError("Количество инструмента должно быть положительным")
    async with get_session_factory()() as session:
        if await _get_row(session, route_operations_table, route_operation_id) is None:
            raise TreeError(f"Операция маршрута с id={route_operation_id} не найдена")
        await _require_reference(session, products_table, product_id, "Изделие")
        result = await session.execute(
            pg_insert(operation_resources_table)
            .values(route_operation_id=route_operation_id, product_id=product_id,
                    quantity=quantity, note=note.strip() if note else None)
            .returning(operation_resources_table.c.id)
        )
        resource_id = result.scalar_one()
        row = (await session.execute(_operation_resource_statement().where(
            operation_resources_table.c.id == resource_id
        ))).mappings().one()
        await session.commit()
        return dict(row)


def _operation_resource_statement():
    return (
        _select(
            operation_resources_table.c.id,
            operation_resources_table.c.route_operation_id,
            operation_resources_table.c.product_id,
            products_table.c.name.label("product_name"),
            operation_resources_table.c.quantity,
            operation_resources_table.c.note,
        )
        .select_from(operation_resources_table)
        .join(products_table, products_table.c.id == operation_resources_table.c.product_id)
    )


async def list_operation_resources(route_operation_id: int) -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        if await _get_row(session, route_operations_table, route_operation_id) is None:
            raise TreeError(f"Операция маршрута с id={route_operation_id} не найдена")
        rows = (await session.execute(
            _operation_resource_statement()
            .where(operation_resources_table.c.route_operation_id == route_operation_id)
            .order_by(operation_resources_table.c.id)
        )).mappings().all()
        return [dict(row) for row in rows]


async def delete_operation_resource(resource_id: int) -> None:
    async with get_session_factory()() as session:
        result = await session.execute(
            delete(operation_resources_table).where(operation_resources_table.c.id == resource_id)
        )
        await session.commit()
        if result.rowcount == 0:
            raise TreeError(f"Ресурс операции с id={resource_id} не найден")


# --- Типовые техпроцессы (0015): Flyweight-шаблон, ссылка и параметры у изделия ---

from src.db.schema import (  # noqa: E402
    category_parameters_table,
    parameters_table,
    typical_process_operations_table,
    typical_process_resources_table,
    typical_processes_table,
)


async def _typical_process_used(session: AsyncSession, typical_process_id: int) -> bool:
    return await session.scalar(
        _select(products_table.c.id).where(products_table.c.typical_process_id == typical_process_id)
    ) is not None


async def _require_typical_process_mutable(session: AsyncSession, typical_process_id: int) -> None:
    if await _typical_process_used(session, typical_process_id):
        raise TreeError("Типовой техпроцесс используется изделиями и неизменяем")


async def create_typical_process(*, code: str, name: str, description: str | None = None) -> dict[str, object]:
    async with get_session_factory()() as session:
        if await _code_taken(session, typical_processes_table, code):
            raise TreeError(f"Нельзя сохранить типовой техпроцесс: обозначение '{code}' уже используется")
        result = await session.execute(
            pg_insert(typical_processes_table)
            .values(code=code.strip(), name=name.strip(), description=description.strip() if description else None)
            .returning(typical_processes_table)
        )
        await session.commit()
        return dict(result.mappings().one())


async def list_typical_processes() -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        rows = (await session.execute(
            _select(typical_processes_table).order_by(typical_processes_table.c.id)
        )).mappings().all()
        return [dict(row) for row in rows]


async def get_typical_process(typical_process_id: int) -> dict[str, object]:
    async with get_session_factory()() as session:
        row = await _get_row(session, typical_processes_table, typical_process_id)
        if row is None:
            raise TreeError(f"Типовой техпроцесс с id={typical_process_id} не найден")
        return dict(row)


async def update_typical_process(
    typical_process_id: int, *, code: str, name: str, description: str | None = None,
) -> dict[str, object]:
    async with get_session_factory()() as session:
        if await _get_row(session, typical_processes_table, typical_process_id) is None:
            raise TreeError(f"Нельзя изменить типовой техпроцесс: id={typical_process_id} не найдено")
        await _require_typical_process_mutable(session, typical_process_id)
        if await _code_taken(session, typical_processes_table, code, exclude_id=typical_process_id):
            raise TreeError(f"Нельзя сохранить типовой техпроцесс: обозначение '{code}' уже используется")
        result = await session.execute(
            update(typical_processes_table).where(typical_processes_table.c.id == typical_process_id)
            .values(code=code.strip(), name=name.strip(), description=description.strip() if description else None)
            .returning(typical_processes_table)
        )
        await session.commit()
        return dict(result.mappings().one())


async def delete_typical_process(typical_process_id: int) -> None:
    async with get_session_factory()() as session:
        if await _get_row(session, typical_processes_table, typical_process_id) is None:
            raise TreeError(f"Нельзя удалить типовой техпроцесс: id={typical_process_id} не найдено")
        await _require_typical_process_mutable(session, typical_process_id)
        await session.execute(delete(typical_processes_table).where(typical_processes_table.c.id == typical_process_id))
        await session.commit()


async def _validate_production_employment(
    session: AsyncSession,
    *,
    operation_class_id: int,
    grc_id: int,
    profession_id: int,
    qualification_id: int,
) -> None:
    await _require_reference(session, operation_classes_table, operation_class_id, "Класс операции")
    await _require_reference(session, grcs_table, grc_id, "ГРЦ")
    await _require_reference(session, professions_table, profession_id, "Профессия")
    qualification = await _get_row(session, enumeration_values_table, qualification_id)
    if qualification is None:
        raise TreeError(f"Значение квалификации с id={qualification_id} не найдено")
    if qualification["item_type"] != "value":
        raise TreeError("Квалификация должна быть конечным значением перечисления")


def _tp_operation_columns():
    return [
        typical_process_operations_table.c.id,
        typical_process_operations_table.c.typical_process_id,
        typical_process_operations_table.c.position,
        typical_process_operations_table.c.operation_class_id,
        operation_classes_table.c.name.label("operation_class_name"),
        typical_process_operations_table.c.grc_id,
        grcs_table.c.name.label("grc_name"),
        typical_process_operations_table.c.profession_id,
        professions_table.c.name.label("profession_name"),
        typical_process_operations_table.c.qualification_id,
        enumeration_values_table.c.value.label("qualification"),
        typical_process_operations_table.c.setup_time,
        typical_process_operations_table.c.piece_time_base,
        typical_process_operations_table.c.piece_time_coef,
        typical_process_operations_table.c.piece_time_parameter_id,
        parameters_table.c.code.label("piece_time_parameter_code"),
    ]


def _tp_operation_statement():
    return (
        _select(*_tp_operation_columns())
        .select_from(typical_process_operations_table)
        .outerjoin(operation_classes_table, operation_classes_table.c.id == typical_process_operations_table.c.operation_class_id)
        .outerjoin(grcs_table, grcs_table.c.id == typical_process_operations_table.c.grc_id)
        .outerjoin(professions_table, professions_table.c.id == typical_process_operations_table.c.profession_id)
        .outerjoin(enumeration_values_table, enumeration_values_table.c.id == typical_process_operations_table.c.qualification_id)
        .outerjoin(parameters_table, parameters_table.c.id == typical_process_operations_table.c.piece_time_parameter_id)
    )


async def _tp_position_taken(session, typical_process_id: int, position: int, exclude_id: int | None = None) -> bool:
    stmt = _select(typical_process_operations_table.c.id).where(
        typical_process_operations_table.c.typical_process_id == typical_process_id,
        typical_process_operations_table.c.position == position,
    )
    if exclude_id is not None:
        stmt = stmt.where(typical_process_operations_table.c.id != exclude_id)
    return await session.scalar(stmt) is not None


async def create_typical_process_operation(
    typical_process_id: int,
    *,
    position: int,
    operation_class_id: int,
    grc_id: int,
    profession_id: int,
    qualification_id: int,
    setup_time: Decimal,
    piece_time_base: Decimal,
    piece_time_coef: Decimal = Decimal("0"),
    piece_time_parameter_id: int | None = None,
) -> dict[str, object]:
    if position < 0:
        raise TreeError("Номер позиции не может быть отрицательным")
    if setup_time < 0:
        raise TreeError("Тпз не может быть отрицательным")
    if piece_time_base < 0:
        raise TreeError("Базовое Тшт не может быть отрицательным")
    if piece_time_coef < 0:
        raise TreeError("Коэффициент Тшт не может быть отрицательным")
    async with get_session_factory()() as session:
        if await _get_row(session, typical_processes_table, typical_process_id) is None:
            raise TreeError(f"Типовой техпроцесс с id={typical_process_id} не найден")
        await _require_typical_process_mutable(session, typical_process_id)
        await _validate_production_employment(
            session, operation_class_id=operation_class_id, grc_id=grc_id,
            profession_id=profession_id, qualification_id=qualification_id,
        )
        if piece_time_parameter_id is not None:
            await _require_reference(session, parameters_table, piece_time_parameter_id, "Параметр")
        if await _tp_position_taken(session, typical_process_id, position):
            raise TreeError(f"Позиция {position} в типовом техпроцессе уже занята")
        result = await session.execute(
            pg_insert(typical_process_operations_table)
            .values(
                typical_process_id=typical_process_id, position=position,
                operation_class_id=operation_class_id, grc_id=grc_id,
                profession_id=profession_id, qualification_id=qualification_id,
                setup_time=setup_time, piece_time_base=piece_time_base,
                piece_time_coef=piece_time_coef, piece_time_parameter_id=piece_time_parameter_id,
            )
            .returning(typical_process_operations_table.c.id)
        )
        operation_id = result.scalar_one()
        row = (await session.execute(
            _tp_operation_statement().where(typical_process_operations_table.c.id == operation_id)
        )).mappings().one()
        await session.commit()
        return dict(row)


async def list_typical_process_operations(typical_process_id: int) -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        if await _get_row(session, typical_processes_table, typical_process_id) is None:
            raise TreeError(f"Типовой техпроцесс с id={typical_process_id} не найден")
        rows = (await session.execute(
            _tp_operation_statement()
            .where(typical_process_operations_table.c.typical_process_id == typical_process_id)
            .order_by(typical_process_operations_table.c.position, typical_process_operations_table.c.id)
        )).mappings().all()
        return [dict(row) for row in rows]


async def update_typical_process_operation(
    operation_id: int,
    *,
    position: int,
    operation_class_id: int,
    grc_id: int,
    profession_id: int,
    qualification_id: int,
    setup_time: Decimal,
    piece_time_base: Decimal,
    piece_time_coef: Decimal = Decimal("0"),
    piece_time_parameter_id: int | None = None,
) -> dict[str, object]:
    if position < 0:
        raise TreeError("Номер позиции не может быть отрицательным")
    if setup_time < 0 or piece_time_base < 0 or piece_time_coef < 0:
        raise TreeError("Времена и коэффициенты не могут быть отрицательными")
    async with get_session_factory()() as session:
        current = await _get_row(session, typical_process_operations_table, operation_id)
        if current is None:
            raise TreeError(f"Нельзя изменить операцию типового техпроцесса: id={operation_id} не найдено")
        await _require_typical_process_mutable(session, current["typical_process_id"])
        await _validate_production_employment(
            session, operation_class_id=operation_class_id, grc_id=grc_id,
            profession_id=profession_id, qualification_id=qualification_id,
        )
        if piece_time_parameter_id is not None:
            await _require_reference(session, parameters_table, piece_time_parameter_id, "Параметр")
        if await _tp_position_taken(session, current["typical_process_id"], position, exclude_id=operation_id):
            raise TreeError(f"Позиция {position} в типовом техпроцессе уже занята")
        await session.execute(
            update(typical_process_operations_table).where(typical_process_operations_table.c.id == operation_id)
            .values(
                position=position, operation_class_id=operation_class_id, grc_id=grc_id,
                profession_id=profession_id, qualification_id=qualification_id,
                setup_time=setup_time, piece_time_base=piece_time_base,
                piece_time_coef=piece_time_coef, piece_time_parameter_id=piece_time_parameter_id,
            )
        )
        row = (await session.execute(
            _tp_operation_statement().where(typical_process_operations_table.c.id == operation_id)
        )).mappings().one()
        await session.commit()
        return dict(row)


async def delete_typical_process_operation(operation_id: int) -> None:
    async with get_session_factory()() as session:
        current = await _get_row(session, typical_process_operations_table, operation_id)
        if current is None:
            raise TreeError(f"Нельзя удалить операцию типового техпроцесса: id={operation_id} не найдено")
        await _require_typical_process_mutable(session, current["typical_process_id"])
        await session.execute(delete(typical_process_operations_table).where(
            typical_process_operations_table.c.id == operation_id
        ))
        await session.commit()


def _tp_resource_statement():
    return (
        _select(
            typical_process_resources_table.c.id,
            typical_process_resources_table.c.tp_operation_id,
            typical_process_resources_table.c.product_id,
            products_table.c.name.label("product_name"),
            typical_process_resources_table.c.unit_id,
            measurement_units_table.c.short_name.label("unit_short_name"),
            typical_process_resources_table.c.quantity_base,
            typical_process_resources_table.c.quantity_coef,
            typical_process_resources_table.c.parameter_id,
            parameters_table.c.code.label("parameter_code"),
        )
        .select_from(typical_process_resources_table)
        .outerjoin(products_table, products_table.c.id == typical_process_resources_table.c.product_id)
        .outerjoin(measurement_units_table, measurement_units_table.c.id == typical_process_resources_table.c.unit_id)
        .outerjoin(parameters_table, parameters_table.c.id == typical_process_resources_table.c.parameter_id)
    )


async def _tp_resource_mutable(session, resource_id: int):
    resource = await _get_row(session, typical_process_resources_table, resource_id)
    if resource is None:
        raise TreeError(f"Нельзя изменить ресурс типового техпроцесса: id={resource_id} не найдено")
    operation = await _get_row(session, typical_process_operations_table, resource["tp_operation_id"])
    await _require_typical_process_mutable(session, operation["typical_process_id"])
    return resource


async def create_typical_process_resource(
    tp_operation_id: int,
    *,
    product_id: int,
    unit_id: int,
    quantity_base: Decimal,
    quantity_coef: Decimal = Decimal("0"),
    parameter_id: int | None = None,
) -> dict[str, object]:
    if quantity_base <= 0:
        raise TreeError("Базовая норма расхода должна быть положительной")
    if quantity_coef < 0:
        raise TreeError("Коэффициент нормы расхода не может быть отрицательным")
    async with get_session_factory()() as session:
        operation = await _get_row(session, typical_process_operations_table, tp_operation_id)
        if operation is None:
            raise TreeError(f"Операция типового техпроцесса с id={tp_operation_id} не найдена")
        await _require_typical_process_mutable(session, operation["typical_process_id"])
        await _require_reference(session, products_table, product_id, "Ресурсное изделие")
        await _require_reference(session, measurement_units_table, unit_id, "Единица измерения")
        if parameter_id is not None:
            await _require_reference(session, parameters_table, parameter_id, "Параметр")
        result = await session.execute(
            pg_insert(typical_process_resources_table)
            .values(
                tp_operation_id=tp_operation_id, product_id=product_id, unit_id=unit_id,
                quantity_base=quantity_base, quantity_coef=quantity_coef, parameter_id=parameter_id,
            )
            .returning(typical_process_resources_table.c.id)
        )
        resource_id = result.scalar_one()
        row = (await session.execute(
            _tp_resource_statement().where(typical_process_resources_table.c.id == resource_id)
        )).mappings().one()
        await session.commit()
        return dict(row)


async def list_typical_process_resources(tp_operation_id: int) -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        if await _get_row(session, typical_process_operations_table, tp_operation_id) is None:
            raise TreeError(f"Операция типового техпроцесса с id={tp_operation_id} не найдена")
        rows = (await session.execute(
            _tp_resource_statement()
            .where(typical_process_resources_table.c.tp_operation_id == tp_operation_id)
            .order_by(typical_process_resources_table.c.id)
        )).mappings().all()
        return [dict(row) for row in rows]


async def update_typical_process_resource(
    resource_id: int,
    *,
    product_id: int,
    unit_id: int,
    quantity_base: Decimal,
    quantity_coef: Decimal = Decimal("0"),
    parameter_id: int | None = None,
) -> dict[str, object]:
    if quantity_base <= 0:
        raise TreeError("Базовая норма расхода должна быть положительной")
    if quantity_coef < 0:
        raise TreeError("Коэффициент нормы расхода не может быть отрицательным")
    async with get_session_factory()() as session:
        await _tp_resource_mutable(session, resource_id)
        await _require_reference(session, products_table, product_id, "Ресурсное изделие")
        await _require_reference(session, measurement_units_table, unit_id, "Единица измерения")
        if parameter_id is not None:
            await _require_reference(session, parameters_table, parameter_id, "Параметр")
        await session.execute(
            update(typical_process_resources_table).where(typical_process_resources_table.c.id == resource_id)
            .values(product_id=product_id, unit_id=unit_id, quantity_base=quantity_base,
                    quantity_coef=quantity_coef, parameter_id=parameter_id)
        )
        row = (await session.execute(
            _tp_resource_statement().where(typical_process_resources_table.c.id == resource_id)
        )).mappings().one()
        await session.commit()
        return dict(row)


async def delete_typical_process_resource(resource_id: int) -> None:
    async with get_session_factory()() as session:
        await _tp_resource_mutable(session, resource_id)
        await session.execute(delete(typical_process_resources_table).where(
            typical_process_resources_table.c.id == resource_id
        ))
        await session.commit()


async def assign_typical_process(product_id: int, typical_process_id: int) -> dict[str, object]:
    async with get_session_factory()() as session:
        product = await _get_row(session, products_table, product_id)
        if product is None:
            raise TreeError(f"Изделие с id={product_id} не найдено")
        if await _get_row(session, typical_processes_table, typical_process_id) is None:
            raise TreeError(f"Типовой техпроцесс с id={typical_process_id} не найден")
        own_route = await session.scalar(
            _select(route_operations_table.c.id).where(route_operations_table.c.product_id == product_id)
        )
        if own_route is not None:
            raise TreeError("У изделия уже есть собственный маршрут")
        formula_parameters = set((await session.execute(
            _select(typical_process_operations_table.c.piece_time_parameter_id).where(
                typical_process_operations_table.c.typical_process_id == typical_process_id,
                typical_process_operations_table.c.piece_time_parameter_id.is_not(None),
            )
        )).scalars().all())
        formula_parameters |= set((await session.execute(
            _select(typical_process_resources_table.c.parameter_id)
            .join(typical_process_operations_table, typical_process_operations_table.c.id == typical_process_resources_table.c.tp_operation_id)
            .where(
                typical_process_operations_table.c.typical_process_id == typical_process_id,
                typical_process_resources_table.c.parameter_id.is_not(None),
            )
        )).scalars().all())
        for parameter_id in sorted(formula_parameters):
            assigned = await session.scalar(
                _select(category_parameters_table.c.id).where(
                    category_parameters_table.c.category_id == product["category_id"],
                    category_parameters_table.c.parameter_id == parameter_id,
                )
            )
            if assigned is None:
                raise TreeError(
                    f"Параметр id={parameter_id} формулы типового техпроцесса не назначен категории изделия"
                )
        await session.execute(
            update(products_table).where(products_table.c.id == product_id)
            .values(typical_process_id=typical_process_id)
        )
        await session.commit()
        return await get_product(product_id)


async def remove_typical_process(product_id: int) -> dict[str, object]:
    async with get_session_factory()() as session:
        product = await _get_row(session, products_table, product_id)
        if product is None:
            raise TreeError(f"Изделие с id={product_id} не найдено")
        await session.execute(
            update(products_table).where(products_table.c.id == product_id).values(typical_process_id=None)
        )
        await session.commit()
        return await get_product(product_id)
