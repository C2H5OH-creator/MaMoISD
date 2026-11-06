from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.schema import categories_table

ROOT_CATEGORY_NAME = "Комплектующие ПК и серверов"


async def get_root_category_id(session: AsyncSession) -> int:
    """Прочитать корень, не создавая и не исправляя данные."""
    roots = (await session.execute(
        select(categories_table.c.id, categories_table.c.name).where(
            categories_table.c.parent_id.is_(None)
        )
    )).all()
    if len(roots) != 1 or roots[0].name != ROOT_CATEGORY_NAME:
        raise RuntimeError("В БД должен существовать единственный корень категорий, созданный миграцией")
    return int(roots[0].id)
