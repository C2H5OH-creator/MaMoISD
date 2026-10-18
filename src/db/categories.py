from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.bootstrap import ensure_root_category
from src.db.engine import get_session_factory
from src.db.errors import TreeError
from src.db.helpers import _get_category_row, _row_to_category_dict
from src.db.schema import categories_table, category_parameters_table, products_table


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
            select(categories_table).order_by(categories_table.c.parent_id, categories_table.c.name)
        )
        return [_row_to_category_dict(row) for row in result.mappings().all()]


async def get_category(category_id: int) -> dict[str, object]:
    async with get_session_factory()() as session:
        row = await _get_category_row(session, category_id)
        if row is None:
            raise TreeError(f"Категория с id={category_id} не найдена")
        return _row_to_category_dict(row)


async def create_category(name: str, parent_id: int | None = None) -> dict[str, object]:
    async with get_session_factory()() as session:
        root_id = await ensure_root_category(session)
        resolved_parent_id = parent_id if parent_id is not None else root_id

        parent = await _get_category_row(session, resolved_parent_id)
        if parent is None:
            raise TreeError(f"Нельзя создать вершину: родитель с id={resolved_parent_id} не найден")

        if await _category_exists_with_name(
            session,
            parent_id=resolved_parent_id,
            name=name,
        ):
            raise TreeError(
                f"Нельзя создать вершину: в родительской категории id={resolved_parent_id} уже есть элемент с именем '{name}'"
            )

        result = await session.execute(
            insert(categories_table)
            .values(name=name.strip(), parent_id=resolved_parent_id)
            .returning(categories_table)
        )
        row = result.mappings().one()
        category_id = int(row["id"])

        parent_parameters = await session.execute(
            select(category_parameters_table).where(
                category_parameters_table.c.category_id == resolved_parent_id
            )
        )
        for parent_parameter in parent_parameters.mappings().all():
            await session.execute(
                insert(category_parameters_table).values(
                    category_id=category_id,
                    parameter_id=int(parent_parameter["parameter_id"]),
                    priority=int(parent_parameter["priority"]),
                    is_required=int(parent_parameter["is_required"]),
                    is_inherited=1,
                    source_category_id=resolved_parent_id,
                    min_value=parent_parameter["min_value"],
                    max_value=parent_parameter["max_value"],
                )
            )
        await session.commit()
        return _row_to_category_dict(row)


async def update_category(category_id: int, *, name: str) -> dict[str, object]:
    async with get_session_factory()() as session:
        category = await _get_category_row(session, category_id)
        if category is None:
            raise TreeError(f"Нельзя изменить вершину: категория с id={category_id} не найдена")
        if category["parent_id"] is None:
            raise TreeError("Нельзя переименовать корневую вершину")

        if await _category_exists_with_name(
            session,
            parent_id=category["parent_id"],
            name=name,
            exclude_id=category_id,
        ):
            raise TreeError(
                f"Нельзя изменить вершину: в этой родительской категории уже есть элемент с именем '{name}'"
            )

        result = await session.execute(
            update(categories_table)
            .where(categories_table.c.id == category_id)
            .values(name=name.strip())
            .returning(categories_table)
        )
        await session.commit()
        row = result.mappings().one()
        return _row_to_category_dict(row)


async def _is_descendant(
    session: AsyncSession,
    *,
    category_id: int,
    possible_ancestor_id: int,
) -> bool:
    current_id = possible_ancestor_id
    while current_id is not None:
        if current_id == category_id:
            return True
        current_id = await session.scalar(
            select(categories_table.c.parent_id).where(categories_table.c.id == current_id)
        )
    return False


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
