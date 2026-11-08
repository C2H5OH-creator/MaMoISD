"""Целостность базовых версий и происхождения позиций модификации."""
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("LOCK TABLE product_versions,bom_items IN ACCESS EXCLUSIVE MODE")
    script = Path(__file__).resolve().parents[1]/"sql"/"0009_modification_integrity.sql"
    for statement in script.read_text(encoding="utf-8").split("-- statement\n"):
        if statement.strip():
            op.execute(sa.text(statement))
    op.execute("SELECT mispris_validate_modification_links()")


def downgrade() -> None:
    op.execute("DROP TRIGGER mispris_bom_origin_guard ON bom_items")
    op.execute("DROP TRIGGER mispris_modification_version_guard ON product_versions")
    for function in ("mispris_guard_bom_origin()","mispris_guard_modification_version()","mispris_validate_modification_links()"):
        op.execute(sa.text(f"DROP FUNCTION {function}"))
