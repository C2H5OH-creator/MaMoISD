"""CREATE_MODIFICATION: новое изделие и полный собственный снимок состава."""
from decimal import Decimal

from sqlalchemy import insert, select

from src.db.bom import _copy_bom_items, _lock, _record_change, _version
from src.db.engine import get_session_factory
from src.db.errors import TreeError
from src.db.products import _product_exists_with_name, get_product
from src.db.schema import products_table, product_versions_table, product_parameter_values_table


async def create_modification(base_version_id: int, *, name: str, reason: str) -> dict[str, object]:
    async with get_session_factory()() as session:
        await _lock(session)
        base = await _version(session, base_version_id)
        if base["status"] != "approved":
            raise TreeError("Модификацию можно создавать только из утверждённой версии")
        product = (await session.execute(select(products_table).where(
            products_table.c.id == base["product_id"],
        ))).mappings().one()
        normalized_name = name.strip()
        if not normalized_name:
            raise TreeError("Название модификации не должно быть пустым")
        if await _product_exists_with_name(session, category_id=product["category_id"], name=normalized_name):
            raise TreeError("В категории уже есть изделие с таким именем")
        frozen = base["snapshot"]["product"]
        created = (await session.execute(insert(products_table).values(
            name=normalized_name, category_id=product["category_id"], quantity=0,
            price=Decimal(frozen["price"]), product_kind=frozen["product_kind"], description=product["description"],
        ).returning(products_table))).mappings().one()
        # Характеристики пока не версионируются: копируем актуальные значения того же класса.
        values = (await session.execute(select(product_parameter_values_table).where(
            product_parameter_values_table.c.product_id == product["id"],
        ))).mappings().all()
        for value in values:
            await session.execute(insert(product_parameter_values_table).values(
                product_id=created["id"], **{key: value[key] for key in (
                    "parameter_id", "val_real", "val_int", "val_str", "val_datetime", "enum_value_id",
                )},
            ))
        version = (await session.execute(insert(product_versions_table).values(
            product_id=created["id"], version_number=1, base_version_id=base_version_id,
        ).returning(product_versions_table))).mappings().one()
        operations = [{"operation": "modification", "base_version_id": base_version_id}]
        operations.extend(await _copy_bom_items(session, base_version_id, version["id"], mark_base=True))
        await _record_change(session, version["id"], reason, "Создана модификация с копией базовой спецификации", operations)
        product_id = created["id"]
        version_result = dict(version)
        await session.commit()
    return {"product": await get_product(product_id), "version": version_result}
