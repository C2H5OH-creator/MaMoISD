"""Защита состава и версий при прямых и параллельных записях."""
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Блокировка исключает запись в старую схему между проверкой и установкой триггеров.
    op.execute("LOCK TABLE product_versions, bom_items, specification_changes IN ACCESS EXCLUSIVE MODE")
    script = Path(__file__).resolve().parents[1] / "sql" / "0007_bom_integrity.sql"
    for statement in script.read_text(encoding="utf-8").split("-- statement\n"):
        if statement.strip():
            op.execute(sa.text(statement))
    # Несовместимый старый граф отклоняется, а не исправляется молча.
    op.execute("SELECT mispris_validate_bom()")


def downgrade() -> None:
    op.execute("DROP TRIGGER mispris_bom_validate ON bom_items")
    op.execute("DROP TRIGGER mispris_bom_item_guard ON bom_items")
    op.execute("DROP TRIGGER mispris_product_version_guard ON product_versions")
    for table in ("specification_changes", "bom_items", "product_versions"):
        op.execute(sa.text(f"DROP TRIGGER mispris_bom_write_lock ON {table}"))
    for function in ("mispris_validate_changed_bom()", "mispris_guard_bom_item()",
                     "mispris_guard_product_version()", "mispris_validate_bom()"):
        op.execute(sa.text(f"DROP FUNCTION {function}"))
