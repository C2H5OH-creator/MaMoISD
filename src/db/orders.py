"""Неизменяемые заказы на допустимые варианты; состав читается из снимка варианта."""
from decimal import Decimal

from sqlalchemy import func, insert, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.bom import _lock
from src.db.configuration import configuration_view
from src.db.engine import get_session_factory
from src.db.errors import TreeError
from src.db.schema import (
    configuration_templates_table, configuration_variants_table,
    orders_table, products_table, product_versions_table,
)

_ORDER_QUERY = select(
    orders_table,
    product_versions_table.c.snapshot['product']['name'].astext.label('product_name'),
    configuration_variants_table.c.name.label('variant_name'),
).join(configuration_variants_table, configuration_variants_table.c.id == orders_table.c.variant_id).join(
    configuration_templates_table, configuration_templates_table.c.id == configuration_variants_table.c.template_id,
).join(product_versions_table, product_versions_table.c.id == configuration_templates_table.c.product_version_id)


async def _order(session: AsyncSession, order_id: int) -> dict[str, object]:
    row = (await session.execute(_ORDER_QUERY.where(orders_table.c.id == order_id))).mappings().one_or_none()
    if row is None:
        raise TreeError(f'Заказ с id={order_id} не найден')
    return dict(row)


async def create_order(*, product_id: int, variant_id: int, quantity: Decimal) -> dict[str, object]:
    async with get_session_factory()() as session:
        await _lock(session)
        if await session.scalar(select(products_table.c.id).where(products_table.c.id == product_id)) is None:
            raise TreeError(f'Изделие с id={product_id} не найдено')
        if await session.scalar(select(configuration_variants_table.c.id).where(
            configuration_variants_table.c.id == variant_id,
        )) is None:
            raise TreeError(f'Вариант исполнения с id={variant_id} не найден')
        # Триггер проверяет вариант, принадлежность изделию и совместимость единиц.
        order_id = await session.scalar(insert(orders_table).values(
            product_id=product_id, variant_id=variant_id, quantity=quantity,
        ).returning(orders_table.c.id))
        result = await _order(session, order_id)
        await session.commit()
        return result


async def get_order(order_id: int) -> dict[str, object]:
    async with get_session_factory()() as session:
        return await _order(session, order_id)


async def list_orders(*, product_id: int | None = None, limit: int = 50, offset: int = 0) -> dict[str, object]:
    query = _ORDER_QUERY
    count = select(func.count().label('total')).select_from(orders_table)
    async with get_session_factory()() as session:
        if product_id is not None:
            if await session.scalar(select(products_table.c.id).where(products_table.c.id == product_id)) is None:
                raise TreeError(f'Изделие с id={product_id} не найдено')
            query = query.where(orders_table.c.product_id == product_id)
            count = count.where(orders_table.c.product_id == product_id)
        # Один снимок запроса для согласованных total и страницы при конкурентном INSERT.
        page = query.order_by(orders_table.c.id.desc()).limit(limit).offset(offset).cte('order_page')
        total = count.cte('order_total')
        rows = (await session.execute(select(page, total.c.total).select_from(
            total.outerjoin(page, true()),
        ).order_by(page.c.id.desc()))).mappings().all()
        return {
            'items': [{key: value for key, value in row.items() if key != 'total'} for row in rows if row['id'] is not None],
            'total': rows[0]['total'], 'limit': limit, 'offset': offset,
        }


async def get_order_specification(order_id: int) -> dict[str, object]:
    async with get_session_factory()() as session:
        order = await _order(session, order_id)
        variant = (await session.execute(select(configuration_variants_table).where(
            configuration_variants_table.c.id == order['variant_id'],
        ))).mappings().one()
    view = await configuration_view(
        variant['template_id'], variant['configuration'], variant['snapshot'], order['quantity'],
    )
    return {'order': order, 'configuration': view['configuration'], 'tree': view['tree'], 'calculation': view['calculation']}
