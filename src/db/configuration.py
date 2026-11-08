"""Декларативные шаблоны, публичный расчёт и неизменяемые варианты исполнения."""
from decimal import Decimal

from sqlalchemy import bindparam, insert, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import RowMapping
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.bom import FIND_BOM_RESULT_SQL, _lock, _version, bom_tree_from_rows
from src.db.bom_calculation import CALCULATE_BOM_RESULT_SQL, bom_calculation_from_rows
from src.db.bom_queries import SNAPSHOT_BOM_CTE
from src.db.engine import get_session_factory
from src.db.errors import TreeError
from src.db.schema import (
    configuration_templates_table, configuration_variants_table,
    products_table, product_versions_table,
)

_BUILD_SQL = text('SELECT mispris_build_configuration(:template_id,:configuration)').bindparams(
    bindparam('configuration', type_=JSONB),
)
_TREE_SQL = text(SNAPSHOT_BOM_CTE + FIND_BOM_RESULT_SQL).bindparams(bindparam('snapshot', type_=JSONB))
_CALC_SQL = text(SNAPSHOT_BOM_CTE + CALCULATE_BOM_RESULT_SQL).bindparams(bindparam('snapshot', type_=JSONB))


async def _template(session: AsyncSession, template_id: int) -> RowMapping:
    row = (await session.execute(select(configuration_templates_table).where(
        configuration_templates_table.c.id == template_id,
    ))).mappings().one_or_none()
    if row is None:
        raise TreeError(f'Шаблон конфигурации с id={template_id} не найден')
    return row


async def create_configuration_template(version_id: int, **payload) -> dict[str, object]:
    async with get_session_factory()() as session:
        await _lock(session)
        version = await _version(session, version_id)
        if version['status'] != 'approved':
            raise TreeError('Шаблон требует утверждённую версию изделия')
        row = (await session.execute(insert(configuration_templates_table).values(
            product_version_id=version_id, **payload,
        ).returning(configuration_templates_table))).mappings().one()
        result = dict(row)
        await session.commit()
        return result


async def get_configuration_template(template_id: int) -> dict[str, object]:
    async with get_session_factory()() as session:
        return dict(await _template(session, template_id))


async def list_configuration_templates(product_id: int, *, version_id: int | None = None) -> list[dict[str, object]]:
    async with get_session_factory()() as session:
        if await session.scalar(select(products_table.c.id).where(products_table.c.id == product_id)) is None:
            raise TreeError(f'Изделие с id={product_id} не найдено')
        if version_id is not None:
            version = await _version(session, version_id)
            if version['product_id'] != product_id:
                raise TreeError('Версия для этого изделия не найдена')
        query = select(configuration_templates_table).join(
            product_versions_table, product_versions_table.c.id == configuration_templates_table.c.product_version_id,
        ).where(product_versions_table.c.product_id == product_id)
        if version_id is not None:
            query = query.where(configuration_templates_table.c.product_version_id == version_id)
        rows = await session.execute(query.order_by(configuration_templates_table.c.id))
        return [dict(row) for row in rows.mappings()]


async def create_configuration_variant(template_id: int, **payload) -> dict[str, object]:
    async with get_session_factory()() as session:
        await _lock(session)
        await _template(session, template_id)
        row = (await session.execute(insert(configuration_variants_table).values(
            template_id=template_id, **payload,
        ).returning(configuration_variants_table))).mappings().one()
        result = dict(row)
        await session.commit()
        return result


async def get_configuration_variant(variant_id: int) -> dict[str, object]:
    async with get_session_factory()() as session:
        row = (await session.execute(select(configuration_variants_table).where(
            configuration_variants_table.c.id == variant_id,
        ))).mappings().one_or_none()
        if row is None:
            raise TreeError(f'Вариант исполнения с id={variant_id} не найден')
        return dict(row)


async def list_configuration_variants(template_id: int) -> list[dict[str, object]]:
    table = configuration_variants_table
    async with get_session_factory()() as session:
        await _template(session, template_id)
        rows = await session.execute(select(
            table.c.id, table.c.template_id, table.c.name, table.c.configuration, table.c.created_at,
        ).where(table.c.template_id == template_id).order_by(table.c.id))
        return [dict(row) for row in rows.mappings()]


async def configuration_view(template_id: int, configuration: dict[str, str], snapshot: dict,
                             production_quantity: Decimal, category_id: int | None = None) -> dict[str, object]:
    values = {'snapshot': snapshot, 'production_quantity': production_quantity, 'category_id': category_id}
    async with get_session_factory()() as session:
        tree_rows = (await session.execute(_TREE_SQL, values)).mappings().all()
        calc_rows = (await session.execute(_CALC_SQL, values)).mappings().all()
    product_id = snapshot['product_id']
    return {
        'template_id': template_id, 'configuration': configuration,
        'tree': bom_tree_from_rows(tree_rows, product_id, snapshot['version_id']),
        'calculation': bom_calculation_from_rows(
            calc_rows, product_id, production_quantity=production_quantity,
            version_id=snapshot['version_id'], category_id=category_id,
        ),
    }


async def preview_configuration(template_id: int, *, configuration: dict[str, str],
                                production_quantity: Decimal) -> dict[str, object]:
    async with get_session_factory()() as session:
        await _template(session, template_id)
        snapshot = await session.scalar(_BUILD_SQL, {'template_id': template_id, 'configuration': configuration})
    return await configuration_view(template_id, configuration, snapshot, production_quantity)


async def view_configuration_variant(variant_id: int, *, production_quantity: Decimal,
                                     category_id: int | None = None) -> dict[str, object]:
    variant = await get_configuration_variant(variant_id)
    return await configuration_view(
        variant['template_id'], variant['configuration'], variant['snapshot'], production_quantity, category_id,
    )
