"""Целостность каталога, точные числа и активация изделий."""

from pathlib import Path

from alembic import context, op
from alembic.util import CommandError
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

INDEXES = [
    ("categories", "uq_categories_parent_name", "uq_categories_parent_name_lower", ["parent_id", "lower(btrim(name))"], None),
    ("products", "uq_products_category_name", "uq_products_category_name_lower", ["category_id", "lower(btrim(name))"], None),
    ("parameters", "uq_parameters_code", "uq_parameters_code_lower", ["lower(btrim(code))"], None),
    ("enumerations", "uq_enumerations_name", "uq_enumerations_name_lower", ["lower(btrim(name))"], None),
    ("measurement_units", "uq_measurement_units_full_name", "uq_measurement_units_full_name_lower", ["lower(btrim(full_name))"], None),
    ("measurement_units", "uq_measurement_units_short_name", "uq_measurement_units_short_name_trim", ["btrim(short_name)"], None),
    ("enumeration_values", "uq_enumeration_values_enum_value", "uq_enumeration_values_enum_value_lower", ["enum_id", "lower(btrim(value))"], "item_type = 'value'"),
]
CHECKS = [
    ("categories", "ck_categories_name_not_blank", "btrim(name) <> ''"),
    ("products", "ck_products_name_not_blank", "btrim(name) <> ''"),
    ("products", "ck_products_price_finite", "price <> 'NaN'::numeric"),
    ("products", "ck_products_status", "status IN ('draft','active')"),
    ("parameters", "ck_parameters_text_not_blank", "btrim(code) <> '' AND btrim(name) <> ''"),
    ("enumerations", "ck_enumerations_name_not_blank", "btrim(name) <> ''"),
    ("enumeration_values", "ck_enumeration_values_value_not_blank", "item_type <> 'value' OR btrim(value) <> ''"),
    ("measurement_units", "ck_measurement_units_text_not_blank", "btrim(full_name) <> '' AND btrim(short_name) <> ''"),
    ("category_parameters", "ck_category_parameters_bounds_finite", "min_value IS DISTINCT FROM 'NaN'::numeric AND max_value IS DISTINCT FROM 'NaN'::numeric"),
    ("product_parameter_values", "ck_product_parameter_values_real_finite", "val_real IS DISTINCT FROM 'NaN'::numeric"),
    ("specifications", "ck_specifications_name_not_blank", "btrim(name) <> ''"),
]
TABLES = ["categories","products","measurement_units","parameters","enumerations","enumeration_values","category_parameters","product_parameter_values","specifications","product_specifications"]


def upgrade() -> None:
    if not context.is_offline_mode():
        for table, _, _, expressions, predicate in INDEXES:
            groups = ", ".join(expressions)
            where = f" WHERE {predicate}" if predicate else ""
            duplicates = op.get_bind().execute(sa.text(
                f"SELECT array_agg(id ORDER BY id) FROM {table}{where} GROUP BY {groups} HAVING count(*) > 1 LIMIT 5"
            )).scalars().all()
            if duplicates:
                raise CommandError(f"Миграция остановлена: дубликаты в {table}, ID: {duplicates}. Сначала согласуйте исправление данных.")
        duplicates = op.get_bind().execute(sa.text(
            "SELECT array_agg(id ORDER BY id) FROM specifications GROUP BY lower(btrim(name)),value,enum_value_id,unit_id,custom_unit_full_name,custom_unit_short_name HAVING count(*)>1 LIMIT 5"
        )).scalars().all()
        if duplicates:
            raise CommandError(f"Миграция остановлена: дубликаты характеристик, ID: {duplicates}")
    op.add_column("products", sa.Column("status", sa.String(10), nullable=False, server_default="draft"))
    op.create_table("catalog_write_guard",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("revision", sa.BigInteger(), nullable=False, server_default="0"),
        sa.CheckConstraint("id = 1", name="ck_catalog_write_guard_singleton"),
    )
    op.execute(sa.text("INSERT INTO catalog_write_guard(id) VALUES (1)"))
    for table, old, new, expressions, predicate in INDEXES:
        op.drop_constraint(old, table, type_="unique")
        op.create_index(new, table, [sa.text(expression) for expression in expressions], unique=True,
                        postgresql_where=sa.text(predicate) if predicate else None)
    op.create_index("uq_categories_single_root", "categories", ["parent_id"], unique=True,
                    postgresql_where=sa.text("parent_id IS NULL"), postgresql_nulls_not_distinct=True)
    for table, name, expression in CHECKS:
        op.create_check_constraint(name, table, expression)
    script = Path(__file__).resolve().parents[1] / "sql" / "0003_integrity.sql"
    for statement in script.read_text(encoding="utf-8").split("-- statement\n"):
        if statement.strip():
            op.execute(sa.text(statement))


def downgrade() -> None:
    for table in TABLES:
        for trigger in ["mispris_validate_products", "mispris_metadata_guard", "mispris_category_guard", "mispris_write_lock"]:
            op.execute(sa.text(f"DROP TRIGGER IF EXISTS {trigger} ON {table}"))
    for function in ["mispris_validate_catalog()", "mispris_validate_changed_products()", "mispris_guard_metadata()", "mispris_guard_category()", "mispris_validate_product(integer)", "mispris_enum_contains_value(integer,integer)", "mispris_lock_catalog_trigger()", "mispris_lock_catalog()"]:
        op.execute(sa.text(f"DROP FUNCTION {function}"))
    for table, name, _ in reversed(CHECKS):
        op.drop_constraint(name, table, type_="check")
    op.drop_index("uq_categories_single_root", table_name="categories")
    original = {
        "uq_categories_parent_name": ["parent_id","name"], "uq_products_category_name": ["category_id","name"],
        "uq_parameters_code": ["code"], "uq_enumerations_name": ["name"],
        "uq_measurement_units_full_name": ["full_name"], "uq_measurement_units_short_name": ["short_name"],
        "uq_enumeration_values_enum_value": ["enum_id","value"],
    }
    for table, old, new, _, _ in reversed(INDEXES):
        op.drop_index(new, table_name=table)
        op.create_unique_constraint(old, table, original[old])
    op.drop_table("catalog_write_guard")
    op.drop_column("products", "status")
