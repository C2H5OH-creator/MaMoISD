from typing import NoReturn

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.category_parameters import _copy_parameter_assignments
from src.db.engine import get_session_factory
from src.db.errors import TreeError
from src.db.helpers import _get_category_row, _get_measurement_unit_row, _row_to_category_dict
from src.db.root import get_root_category_id
from src.db.schema import categories_table, products_table


async def _category_exists_with_name(
    session: AsyncSession,
    *,
    parent_id: int | None,
    name: str,
    exclude_id: int | None = None,
) -> bool:
    stmt = select(categories_table.c.id).where(
        categories_table.c.parent_id == parent_id,
        func.lower(categories_table.c.name) == name.lower(),
    )
    if exclude_id is not None:
        stmt = stmt.where(categories_table.c.id != exclude_id)
    return await session.scalar(stmt) is not None


async def list_categories() -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        result = await session.execute(
            select(categories_table).order_by(
                categories_table.c.parent_id.asc().nulls_first(), categories_table.c.sort_order,
                categories_table.c.name, categories_table.c.id,
            )
        )
        return [_row_to_category_dict(row) for row in result.mappings().all()]


async def get_category(category_id: int) -> dict[str, object]:
    async with get_session_factory()() as session:
        row = await _get_category_row(session, category_id)
        if row is None:
            raise TreeError(f"Категория с id={category_id} не найдена")
        return _row_to_category_dict(row)


async def _validate_quantity_unit(session: AsyncSession, unit_id: int | None) -> None:
    if unit_id is not None and await _get_measurement_unit_row(session, unit_id) is None:
        raise TreeError(f"Единица измерения с id={unit_id} не найдена")


def _raise_category_integrity_error(exc: IntegrityError) -> NoReturn:
    constraint = getattr(exc.orig.__cause__, "constraint_name", None)
    if constraint == "uq_categories_code_lower":
        raise TreeError("Обозначение категории уже используется") from exc
    raise exc


async def create_category(
    name: str, parent_id: int | None = None, *, code: str,
    sort_order: int = 0, quantity_unit_id: int | None = None,
) -> dict[str, object]:
    try:
        async with get_session_factory()() as session:
            root_id = await get_root_category_id(session)
            resolved_parent_id = parent_id if parent_id is not None else root_id
            if await _get_category_row(session, resolved_parent_id) is None:
                raise TreeError(f"Родительская категория с id={resolved_parent_id} не найдена")
            if await _category_exists_with_name(session, parent_id=resolved_parent_id, name=name):
                raise TreeError("В родительской категории уже есть элемент с таким именем")
            await _validate_quantity_unit(session, quantity_unit_id)
            result = await session.execute(
                insert(categories_table).values(
                    name=name.strip(), parent_id=resolved_parent_id, code=code.strip(),
                    sort_order=sort_order, quantity_unit_id=quantity_unit_id,
                ).returning(categories_table)
            )
            row = result.mappings().one()
            await _copy_parameter_assignments(
                session, resolved_parent_id, select(categories_table.c.id).where(
                    categories_table.c.id == int(row["id"])
                ),
            )
            await session.commit()
            return _row_to_category_dict(row)
    except IntegrityError as exc:
        _raise_category_integrity_error(exc)


async def update_category(category_id: int, *, changes: dict[str, object]) -> dict[str, object]:
    try:
        async with get_session_factory()() as session:
            category = await _get_category_row(session, category_id)
            if category is None:
                raise TreeError(f"Категория с id={category_id} не найдена")
            if not changes or set(changes) - {"name", "code", "sort_order", "quantity_unit_id"}:
                raise TreeError("Недопустимый набор изменений категории")
            if category["parent_id"] is None:
                if "name" in changes and changes["name"] != category["name"]:
                    raise TreeError("Нельзя переименовать корневую вершину")
                if "code" in changes and changes["code"] != category["code"]:
                    raise TreeError("Нельзя изменить обозначение корневой вершины")
            if "name" in changes and await _category_exists_with_name(
                session, parent_id=category["parent_id"], name=str(changes["name"]), exclude_id=category_id,
            ):
                raise TreeError("В родительской категории уже есть элемент с таким именем")
            if "quantity_unit_id" in changes:
                await _validate_quantity_unit(session, changes["quantity_unit_id"])
            result = await session.execute(
                update(categories_table).where(categories_table.c.id == category_id)
                .values(**changes).returning(categories_table)
            )
            await session.commit()
            return _row_to_category_dict(result.mappings().one())
    except IntegrityError as exc:
        _raise_category_integrity_error(exc)


async def _is_descendant(
    session: AsyncSession,
    *,
    category_id: int,
    possible_ancestor_id: int,
) -> bool:
    ancestors = select(categories_table.c.id, categories_table.c.parent_id).where(
        categories_table.c.id == possible_ancestor_id
    ).cte("ancestors", recursive=True)
    ancestors = ancestors.union(
        select(categories_table.c.id, categories_table.c.parent_id).join(
            ancestors, categories_table.c.id == ancestors.c.parent_id
        )
    )
    return await session.scalar(
        select(ancestors.c.id).where(ancestors.c.id == category_id).limit(1)
    ) is not None


async def move_category(category_id: int, new_parent_id: int) -> dict[str, object]:
    async with get_session_factory()() as session:
        category = await _get_category_row(session, category_id)
        if category is None:
            raise TreeError(f"Нельзя переместить вершину: категория с id={category_id} не найдена")
        if category["parent_id"] is None:
            raise TreeError("Нельзя перемещать корневую вершину")

        parent = await _get_category_row(session, new_parent_id)
        if parent is None:
            raise TreeError(
                f"Нельзя переместить вершину: новая родительская категория с id={new_parent_id} не найдена"
            )
        if category_id == new_parent_id:
            raise TreeError("Нельзя переместить вершину в саму себя")
        if await _is_descendant(
            session,
            category_id=category_id,
            possible_ancestor_id=new_parent_id,
        ):
            raise TreeError("Нельзя переместить вершину в собственного потомка")
        if await _category_exists_with_name(
            session,
            parent_id=new_parent_id,
            name=str(category["name"]),
            exclude_id=category_id,
        ):
            raise TreeError(
                f"Нельзя переместить вершину: в целевой категории уже есть элемент с именем '{category['name']}'"
            )

        result = await session.execute(
            update(categories_table)
            .where(categories_table.c.id == category_id)
            .values(parent_id=new_parent_id)
            .returning(categories_table)
        )
        await session.commit()
        row = result.mappings().one()
        return _row_to_category_dict(row)


async def delete_category(category_id: int) -> None:
    async with get_session_factory()() as session:
        category = await _get_category_row(session, category_id)
        if category is None:
            raise TreeError(f"Нельзя удалить вершину: категория с id={category_id} не найдена")
        if category["parent_id"] is None:
            raise TreeError("Нельзя удалить корневую вершину")

        has_children = await session.scalar(
            select(categories_table.c.id).where(categories_table.c.parent_id == category_id)
        )
        if has_children is not None:
            raise TreeError("Нельзя удалить вершину: у нее есть дочерние категории")

        has_products = await session.scalar(
            select(products_table.c.id).where(products_table.c.category_id == category_id)
        )
        if has_products is not None:
            raise TreeError("Нельзя удалить вершину: в ней есть комплектующие")

        await session.execute(
            delete(categories_table).where(categories_table.c.id == category_id)
        )
        await session.commit()
