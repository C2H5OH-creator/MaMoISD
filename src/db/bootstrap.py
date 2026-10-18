from sqlalchemy import func, insert, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.engine import get_engine, get_session_factory
from src.db.schema import categories_table, metadata, product_specifications_table
from src.db.specifications import _get_or_create_canonical_specification

ROOT_CATEGORY_NAME = "Комплектующие ПК и серверов"


async def create_tables() -> None:
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(metadata.create_all)

    async with get_session_factory()() as session:
        await ensure_root_category(session)
        await prepare_enumerations_schema(session)
        await migrate_legacy_specifications(session)
        await prepare_specifications_schema(session)
        await session.commit()


async def prepare_enumerations_schema(session: AsyncSession) -> None:
    await session.execute(
        text("ALTER TABLE enumeration_values ADD COLUMN IF NOT EXISTS item_type VARCHAR(20)")
    )
    await session.execute(
        text("ALTER TABLE enumeration_values ADD COLUMN IF NOT EXISTS child_enum_id INTEGER")
    )
    await session.execute(
        text("ALTER TABLE enumeration_values ALTER COLUMN item_type SET DEFAULT 'value'")
    )
    await session.execute(
        text("UPDATE enumeration_values SET item_type = 'value' WHERE item_type IS NULL")
    )
    await session.execute(
        text("ALTER TABLE enumeration_values ALTER COLUMN item_type SET NOT NULL")
    )
    await session.execute(
        text("ALTER TABLE enumeration_values ALTER COLUMN value DROP NOT NULL")
    )
    await session.execute(
        text(
            """
            DO $$
            BEGIN
                IF to_regclass('public.enumeration_children') IS NOT NULL THEN
                    INSERT INTO enumeration_values (
                        enum_id,
                        item_type,
                        value,
                        child_enum_id,
                        priority,
                        description,
                        created_at,
                        updated_at
                    )
                    SELECT
                        enum_id,
                        'enum',
                        NULL,
                        child_enum_id,
                        priority,
                        description,
                        created_at,
                        updated_at
                    FROM enumeration_children ec
                    WHERE NOT EXISTS (
                        SELECT 1
                        FROM enumeration_values ev
                        WHERE ev.enum_id = ec.enum_id
                          AND ev.child_enum_id = ec.child_enum_id
                    );
                END IF;
            END $$;
            """
        )
    )
    await session.execute(
        text("ALTER TABLE enumeration_values DROP CONSTRAINT IF EXISTS fk_enumeration_values_child_enum_id")
    )
    await session.execute(
        text("ALTER TABLE enumeration_values DROP CONSTRAINT IF EXISTS ck_enumeration_values_item_type")
    )
    await session.execute(
        text("ALTER TABLE enumeration_values DROP CONSTRAINT IF EXISTS ck_enumeration_values_payload_by_type")
    )
    await session.execute(
        text("ALTER TABLE enumeration_values DROP CONSTRAINT IF EXISTS ck_enumeration_values_not_self_child")
    )
    await session.execute(
        text("ALTER TABLE enumeration_values DROP CONSTRAINT IF EXISTS uq_enumeration_values_enum_child")
    )
    await session.execute(
        text(
            """
            ALTER TABLE enumeration_values
            ADD CONSTRAINT fk_enumeration_values_child_enum_id
            FOREIGN KEY (child_enum_id)
            REFERENCES enumerations(id)
            ON DELETE CASCADE
            """
        )
    )
    await session.execute(
        text(
            """
            ALTER TABLE enumeration_values
            ADD CONSTRAINT ck_enumeration_values_item_type
            CHECK (item_type IN ('value', 'enum'))
            """
        )
    )
    await session.execute(
        text(
            """
            ALTER TABLE enumeration_values
            ADD CONSTRAINT ck_enumeration_values_payload_by_type
            CHECK (
                (item_type = 'value' AND value IS NOT NULL AND child_enum_id IS NULL)
                OR
                (item_type = 'enum' AND value IS NULL AND child_enum_id IS NOT NULL)
            )
            """
        )
    )
    await session.execute(
        text(
            """
            ALTER TABLE enumeration_values
            ADD CONSTRAINT ck_enumeration_values_not_self_child
            CHECK (child_enum_id IS NULL OR enum_id <> child_enum_id)
            """
        )
    )
    await session.execute(
        text(
            """
            ALTER TABLE enumeration_values
            ADD CONSTRAINT uq_enumeration_values_enum_child
            UNIQUE (enum_id, child_enum_id)
            """
        )
    )
    await session.execute(text("DROP TABLE IF EXISTS enumeration_children"))


async def prepare_specifications_schema(session: AsyncSession) -> None:
    await session.execute(
        text("ALTER TABLE specifications DROP CONSTRAINT IF EXISTS specifications_product_id_fkey")
    )
    await session.execute(
        text("ALTER TABLE specifications DROP COLUMN IF EXISTS product_id")
    )
    await session.execute(
        text("ALTER TABLE specifications ADD COLUMN IF NOT EXISTS enum_value_id INTEGER")
    )
    await session.execute(
        text("ALTER TABLE specifications ADD COLUMN IF NOT EXISTS unit_id INTEGER")
    )
    await session.execute(
        text("ALTER TABLE specifications ADD COLUMN IF NOT EXISTS custom_unit_full_name VARCHAR(255)")
    )
    await session.execute(
        text("ALTER TABLE specifications ADD COLUMN IF NOT EXISTS custom_unit_short_name VARCHAR(50)")
    )
    await session.execute(
        text("ALTER TABLE specifications ALTER COLUMN value DROP NOT NULL")
    )
    await session.execute(
        text("ALTER TABLE specifications DROP CONSTRAINT IF EXISTS ck_specifications_value_xor_enum_value_id")
    )
    await session.execute(
        text("ALTER TABLE specifications DROP CONSTRAINT IF EXISTS fk_specifications_enum_value_id")
    )
    await session.execute(
        text("ALTER TABLE specifications DROP CONSTRAINT IF EXISTS fk_specifications_unit_id")
    )
    await session.execute(
        text("ALTER TABLE specifications DROP CONSTRAINT IF EXISTS ck_specifications_unit_id_xor_custom_unit")
    )
    await session.execute(
        text("ALTER TABLE specifications DROP CONSTRAINT IF EXISTS ck_specifications_custom_unit_complete")
    )
    await session.execute(
        text("ALTER TABLE specifications DROP CONSTRAINT IF EXISTS ck_specifications_enum_value_without_unit")
    )
    await session.execute(
        text(
            """
            ALTER TABLE specifications
            ADD CONSTRAINT fk_specifications_enum_value_id
            FOREIGN KEY (enum_value_id)
            REFERENCES enumeration_values(id)
            ON DELETE RESTRICT
            """
        )
    )
    await session.execute(
        text(
            """
            ALTER TABLE specifications
            ADD CONSTRAINT fk_specifications_unit_id
            FOREIGN KEY (unit_id)
            REFERENCES measurement_units(id)
            ON DELETE RESTRICT
            """
        )
    )
    await session.execute(
        text(
            """
            ALTER TABLE specifications
            ADD CONSTRAINT ck_specifications_value_xor_enum_value_id
            CHECK (
                (value IS NOT NULL AND enum_value_id IS NULL)
                OR
                (value IS NULL AND enum_value_id IS NOT NULL)
            )
            """
        )
    )
    await session.execute(
        text(
            """
            ALTER TABLE specifications
            ADD CONSTRAINT ck_specifications_unit_id_xor_custom_unit
            CHECK (
                (unit_id IS NULL)
                OR
                (custom_unit_full_name IS NULL AND custom_unit_short_name IS NULL)
            )
            """
        )
    )
    await session.execute(
        text(
            """
            ALTER TABLE specifications
            ADD CONSTRAINT ck_specifications_custom_unit_complete
            CHECK (
                (custom_unit_full_name IS NULL AND custom_unit_short_name IS NULL)
                OR
                (custom_unit_full_name IS NOT NULL AND custom_unit_short_name IS NOT NULL)
            )
            """
        )
    )
    await session.execute(
        text(
            """
            ALTER TABLE specifications
            ADD CONSTRAINT ck_specifications_enum_value_without_unit
            CHECK (
                enum_value_id IS NULL
                OR
                (
                    unit_id IS NULL
                    AND custom_unit_full_name IS NULL
                    AND custom_unit_short_name IS NULL
                )
            )
            """
        )
    )


async def ensure_root_category(session: AsyncSession) -> int:
    root_id = await session.scalar(
        select(categories_table.c.id).where(
            categories_table.c.parent_id.is_(None),
            categories_table.c.name == ROOT_CATEGORY_NAME,
        )
    )
    if root_id is None:
        result = await session.execute(
            insert(categories_table)
            .values(name=ROOT_CATEGORY_NAME, parent_id=None)
            .returning(categories_table.c.id)
        )
        root_id = int(result.scalar_one())
    else:
        root_id = int(root_id)

    # Repair old data created before the dedicated root logic:
    # every top-level category except the real root becomes its child.
    orphan_rows = await session.execute(
        select(categories_table.c.id, categories_table.c.name).where(
            categories_table.c.parent_id.is_(None),
            categories_table.c.id != root_id,
        )
    )
    for orphan in orphan_rows:
        duplicate_id = await session.scalar(
            select(categories_table.c.id).where(
                categories_table.c.parent_id == root_id,
                func.lower(categories_table.c.name) == orphan.name.lower(),
            )
        )
        if duplicate_id is not None:
            continue
        await session.execute(
            update(categories_table)
            .where(categories_table.c.id == orphan.id)
            .values(parent_id=root_id)
        )

    return root_id


async def migrate_legacy_specifications(session: AsyncSession) -> None:
    has_legacy_column = await session.scalar(
        text(
            """
            SELECT EXISTS (
                SELECT 1
                FROM information_schema.columns
                WHERE table_name = 'specifications'
                  AND column_name = 'product_id'
            )
            """
        )
    )
    if not has_legacy_column:
        return

    legacy_specs_result = await session.execute(
        text(
            """
            SELECT id, product_id, name, value
            FROM specifications
            WHERE product_id IS NOT NULL
            """
        )
    )
    legacy_specs = legacy_specs_result.mappings().all()

    for legacy_spec in legacy_specs:
        canonical_spec = await _get_or_create_canonical_specification(
            session,
            name=str(legacy_spec["name"]),
            value=str(legacy_spec["value"]),
        )
        link_exists = await session.scalar(
            select(product_specifications_table.c.product_id).where(
                product_specifications_table.c.product_id == int(legacy_spec["product_id"]),
                product_specifications_table.c.specification_id == int(canonical_spec["id"]),
            )
        )
        if link_exists is None:
            await session.execute(
                insert(product_specifications_table).values(
                    product_id=int(legacy_spec["product_id"]),
                    specification_id=int(canonical_spec["id"]),
                )
            )
