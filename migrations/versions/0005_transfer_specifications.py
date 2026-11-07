"""Перенос старых характеристик в типизированные параметры."""

from pathlib import Path

import sqlalchemy as sa
from alembic import context, op
from alembic.util import CommandError

from migrations.specification_transfer_0005 import transfer_specifications

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

SQL_DIRECTORY = Path(__file__).resolve().parents[1] / "sql"


def _replace_functions(filename, names):
    script = (SQL_DIRECTORY / filename).read_text(encoding="utf-8")
    for statement in script.split("-- statement\n"):
        stripped = statement.lstrip()
        if not any(stripped.startswith(f"CREATE FUNCTION {name}()") for name in names):
            continue
        statement = statement.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
        op.execute(sa.text(statement))


def upgrade() -> None:
    if context.is_offline_mode():
        raise CommandError(
            "Ревизия 0005 переносит данные и требует online-подключения к PostgreSQL; "
            "offline SQL для неё не формируется"
        )
    transfer_specifications(op.get_bind())
    script = (SQL_DIRECTORY / "0005_catalog_without_specifications.sql").read_text(encoding="utf-8")
    for statement in script.split("-- statement\n"):
        if statement.strip():
            op.execute(sa.text(statement))
    op.drop_table("product_specifications")
    op.drop_table("specifications")


def downgrade() -> None:
    op.create_table(
        "specifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("value", sa.String(1000)),
        sa.Column("enum_value_id", sa.Integer(), sa.ForeignKey(
            "enumeration_values.id", ondelete="RESTRICT", name="fk_specifications_enum_value_id"
        )),
        sa.Column("unit_id", sa.Integer(), sa.ForeignKey(
            "measurement_units.id", ondelete="RESTRICT", name="fk_specifications_unit_id"
        )),
        sa.Column("custom_unit_full_name", sa.String(255)),
        sa.Column("custom_unit_short_name", sa.String(50)),
        sa.CheckConstraint(
            "(value IS NOT NULL AND enum_value_id IS NULL) OR "
            "(value IS NULL AND enum_value_id IS NOT NULL)",
            name="ck_specifications_value_xor_enum_value_id",
        ),
        sa.CheckConstraint(
            "(unit_id IS NULL) OR "
            "(custom_unit_full_name IS NULL AND custom_unit_short_name IS NULL)",
            name="ck_specifications_unit_id_xor_custom_unit",
        ),
        sa.CheckConstraint(
            "(custom_unit_full_name IS NULL AND custom_unit_short_name IS NULL) OR "
            "(custom_unit_full_name IS NOT NULL AND custom_unit_short_name IS NOT NULL)",
            name="ck_specifications_custom_unit_complete",
        ),
        sa.CheckConstraint(
            "enum_value_id IS NULL OR "
            "(unit_id IS NULL AND custom_unit_full_name IS NULL AND custom_unit_short_name IS NULL)",
            name="ck_specifications_enum_value_without_unit",
        ),
        sa.CheckConstraint("btrim(name) <> ''", name="ck_specifications_name_not_blank"),
    )
    op.create_table(
        "product_specifications",
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("specification_id", sa.Integer(), sa.ForeignKey("specifications.id", ondelete="CASCADE"), primary_key=True),
    )
    _replace_functions(
        "0003_integrity.sql", {"mispris_guard_metadata", "mispris_validate_catalog"}
    )
    op.execute(sa.text(
        "CREATE TRIGGER mispris_write_lock BEFORE INSERT OR UPDATE OR DELETE ON specifications "
        "FOR EACH STATEMENT EXECUTE FUNCTION mispris_lock_catalog_trigger()"
    ))
    op.execute(sa.text(
        "CREATE TRIGGER mispris_write_lock BEFORE INSERT OR UPDATE OR DELETE ON product_specifications "
        "FOR EACH STATEMENT EXECUTE FUNCTION mispris_lock_catalog_trigger()"
    ))
    op.execute(sa.text(
        "CREATE TRIGGER mispris_metadata_guard BEFORE INSERT OR UPDATE ON specifications "
        "FOR EACH ROW EXECUTE FUNCTION mispris_guard_metadata()"
    ))
