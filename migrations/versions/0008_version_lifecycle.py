"""Снимки утверждённых версий, происхождение черновиков и неизменяемая история."""
from pathlib import Path

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("LOCK TABLE product_versions,bom_items,specification_changes,products,measurement_units,categories IN ACCESS EXCLUSIVE MODE")
    op.execute("SELECT mispris_validate_bom()")
    # Старая 0007 не обеспечивала транзитивную неизменяемость. Не утверждаем чужие черновики молча.
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM bom_items b JOIN product_versions p ON p.id=b.parent_version_id
                   JOIN product_versions c ON c.id=b.component_version_id WHERE p.status='approved' AND c.status<>'approved') THEN
            RAISE EXCEPTION 'Миграция 0008: сначала утвердите компоненты существующих approved-версий на ревизии 0007';
        END IF;
    END $$""")
    op.add_column("product_versions",sa.Column("source_version_id",sa.Integer()))
    op.add_column("product_versions",sa.Column("snapshot",JSONB()))
    op.create_foreign_key("fk_product_versions_source_version_id","product_versions","product_versions",["source_version_id"],["id"],ondelete="RESTRICT")
    op.create_index("ix_product_versions_source_version_id","product_versions",["source_version_id"])
    op.create_check_constraint("ck_product_versions_not_own_source","product_versions","source_version_id IS NULL OR source_version_id <> id")
    script = Path(__file__).resolve().parents[1]/"sql"/"0008_version_lifecycle.sql"
    # Снимки существующих approved фиксируют данные на момент обновления, не восстанавливают прошлые цены.
    op.execute("DROP TRIGGER mispris_product_version_guard ON product_versions")
    op.execute("DROP TRIGGER mispris_bom_write_lock ON product_versions")
    for statement in script.read_text(encoding="utf-8").split("-- statement\n"):
        if statement.strip():
            op.execute(sa.text(statement))
    op.execute("UPDATE product_versions SET snapshot=mispris_capture_version(id) WHERE status='approved'")
    op.execute("""DO $$ DECLARE v integer; BEGIN
        FOR v IN SELECT id FROM product_versions WHERE status='approved' LOOP
            PERFORM mispris_validate_version_units(v);
        END LOOP;
    END $$""")
    op.create_check_constraint("ck_product_versions_snapshot_status","product_versions",
        "(status='draft' AND snapshot IS NULL) OR (status='approved' AND snapshot IS NOT NULL AND jsonb_typeof(snapshot)='object')")
    op.execute("CREATE TRIGGER mispris_product_version_guard BEFORE INSERT OR UPDATE OR DELETE ON product_versions FOR EACH ROW EXECUTE FUNCTION mispris_guard_product_version()")
    op.execute("CREATE TRIGGER mispris_bom_write_lock BEFORE INSERT OR UPDATE OR DELETE ON product_versions FOR EACH STATEMENT EXECUTE FUNCTION mispris_lock_catalog_trigger()")


def downgrade() -> None:
    op.execute("DROP TRIGGER mispris_change_history_guard ON specification_changes")
    op.execute("DROP FUNCTION mispris_guard_change_history()")
    # Восстановить именно замороженную функцию 0007, без зависимости от текущей модели приложения.
    script = (Path(__file__).resolve().parents[1]/"sql"/"0007_bom_integrity.sql").read_text(encoding="utf-8")
    function = next(part for part in script.split("-- statement\n") if part.strip().startswith("CREATE FUNCTION mispris_guard_product_version()"))
    op.execute(sa.text(function.replace("CREATE FUNCTION","CREATE OR REPLACE FUNCTION",1)))
    op.drop_constraint("ck_product_versions_snapshot_status","product_versions",type_="check")
    op.drop_constraint("ck_product_versions_not_own_source","product_versions",type_="check")
    op.drop_index("ix_product_versions_source_version_id",table_name="product_versions")
    op.drop_constraint("fk_product_versions_source_version_id","product_versions",type_="foreignkey")
    op.drop_column("product_versions","snapshot")
    op.drop_column("product_versions","source_version_id")
    op.execute("DROP FUNCTION mispris_validate_version_units(integer)")
    op.execute("DROP FUNCTION mispris_capture_version(integer)")
