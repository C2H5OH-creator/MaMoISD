"""Типовые техпроцессы: неизменяемый шаблон (Flyweight), ссылка и параметры у изделия."""
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "typical_processes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.String(1000)),
        sa.CheckConstraint("btrim(code) <> ''", name="ck_typical_processes_code_not_blank"),
        sa.CheckConstraint("btrim(name) <> ''", name="ck_typical_processes_name_not_blank"),
    )
    op.execute("CREATE UNIQUE INDEX uq_typical_processes_code_lower ON typical_processes(lower(code))")

    op.create_table(
        "typical_process_operations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("typical_process_id", sa.Integer(), sa.ForeignKey(
            "typical_processes.id", ondelete="CASCADE", name="fk_tp_operations_process_id",
        ), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("operation_class_id", sa.Integer(), sa.ForeignKey(
            "operation_classes.id", ondelete="RESTRICT", name="fk_tp_operations_operation_class_id",
        ), nullable=False),
        sa.Column("grc_id", sa.Integer(), sa.ForeignKey(
            "grcs.id", ondelete="RESTRICT", name="fk_tp_operations_grc_id",
        ), nullable=False),
        sa.Column("profession_id", sa.Integer(), sa.ForeignKey(
            "professions.id", ondelete="RESTRICT", name="fk_tp_operations_profession_id",
        ), nullable=False),
        sa.Column("qualification_id", sa.Integer(), sa.ForeignKey(
            "enumeration_values.id", ondelete="RESTRICT", name="fk_tp_operations_qualification_id",
        ), nullable=False),
        sa.Column("setup_time", sa.Numeric(18, 6), nullable=False),
        sa.Column("piece_time_base", sa.Numeric(18, 6), nullable=False),
        sa.Column("piece_time_coef", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("piece_time_parameter_id", sa.Integer(), sa.ForeignKey(
            "parameters.id", ondelete="RESTRICT", name="fk_tp_operations_piece_time_parameter_id",
        )),
        sa.UniqueConstraint("typical_process_id", "position", name="uq_tp_operations_process_position"),
        sa.CheckConstraint("position >= 0", name="ck_tp_operations_position_non_negative"),
        sa.CheckConstraint(
            "setup_time >= 0 AND setup_time <> 'NaN'::numeric",
            name="ck_tp_operations_setup_time_valid",
        ),
        sa.CheckConstraint(
            "piece_time_base >= 0 AND piece_time_base <> 'NaN'::numeric",
            name="ck_tp_operations_piece_time_base_valid",
        ),
        sa.CheckConstraint(
            "piece_time_coef >= 0 AND piece_time_coef <> 'NaN'::numeric",
            name="ck_tp_operations_piece_time_coef_valid",
        ),
    )

    op.create_table(
        "typical_process_resources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tp_operation_id", sa.Integer(), sa.ForeignKey(
            "typical_process_operations.id", ondelete="CASCADE", name="fk_tp_resources_operation_id",
        ), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey(
            "products.id", ondelete="RESTRICT", name="fk_tp_resources_product_id",
        ), nullable=False),
        sa.Column("unit_id", sa.Integer(), sa.ForeignKey(
            "measurement_units.id", ondelete="RESTRICT", name="fk_tp_resources_unit_id",
        ), nullable=False),
        sa.Column("quantity_base", sa.Numeric(18, 6), nullable=False),
        sa.Column("quantity_coef", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("parameter_id", sa.Integer(), sa.ForeignKey(
            "parameters.id", ondelete="RESTRICT", name="fk_tp_resources_parameter_id",
        )),
        sa.CheckConstraint(
            "quantity_base > 0 AND quantity_base <> 'NaN'::numeric",
            name="ck_tp_resources_quantity_base_valid",
        ),
        sa.CheckConstraint(
            "quantity_coef >= 0 AND quantity_coef <> 'NaN'::numeric",
            name="ck_tp_resources_quantity_coef_valid",
        ),
    )

    op.add_column(
        "products",
        sa.Column("typical_process_id", sa.Integer(), sa.ForeignKey(
            "typical_processes.id", ondelete="RESTRICT", name="fk_products_typical_process_id",
        )),
    )

    script = Path(__file__).resolve().parents[1] / "sql" / "0015_typical_processes.sql"
    for statement in script.read_text(encoding="utf-8").split("-- statement\n"):
        if statement.strip():
            op.execute(sa.text(statement))


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS mispris_route_vs_typical_guard ON route_operations")
    op.execute("DROP TRIGGER IF EXISTS mispris_product_typical_process_guard ON products")
    op.drop_column("products", "typical_process_id")
    op.drop_table("typical_process_resources")
    op.drop_table("typical_process_operations")
    op.drop_table("typical_processes")
    for signature in [
        "mispris_guard_product_typical_process()",
        "mispris_guard_route_vs_typical_process()",
        "mispris_guard_typical_process_child()",
        "mispris_guard_typical_process()",
    ]:
        op.execute(sa.text(f"DROP FUNCTION {signature}"))
