"""Маршрут изделия: операции (TM1), входные ресурсы (IN_RES1), инструмент и оснастка."""
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "route_operations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey(
            "products.id", ondelete="RESTRICT", name="fk_route_operations_product_id",
        ), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255)),
        sa.Column("operation_class_id", sa.Integer(), sa.ForeignKey(
            "operation_classes.id", ondelete="RESTRICT", name="fk_route_operations_operation_class_id",
        )),
        sa.Column("grc_id", sa.Integer(), sa.ForeignKey(
            "grcs.id", ondelete="RESTRICT", name="fk_route_operations_grc_id",
        )),
        sa.Column("profession_id", sa.Integer(), sa.ForeignKey(
            "professions.id", ondelete="RESTRICT", name="fk_route_operations_profession_id",
        )),
        sa.Column("qualification_id", sa.Integer(), sa.ForeignKey(
            "enumeration_values.id", ondelete="RESTRICT", name="fk_route_operations_qualification_id",
        )),
        sa.Column("setup_time", sa.Numeric(18, 6)),
        sa.Column("piece_time", sa.Numeric(18, 6)),
        sa.Column("lead_time", sa.Numeric(18, 6)),
        sa.Column("resource_product_id", sa.Integer(), sa.ForeignKey(
            "products.id", ondelete="RESTRICT", name="fk_route_operations_resource_product_id",
        )),
        sa.Column("service_product_id", sa.Integer(), sa.ForeignKey(
            "products.id", ondelete="RESTRICT", name="fk_route_operations_service_product_id",
        )),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("product_id", "position", name="uq_route_operations_product_position"),
        sa.CheckConstraint("kind IN ('production','purchase')", name="ck_route_operations_kind"),
        sa.CheckConstraint("position >= 0", name="ck_route_operations_position_non_negative"),
        sa.CheckConstraint(
            "setup_time IS NULL OR (setup_time >= 0 AND setup_time <> 'NaN'::numeric)",
            name="ck_route_operations_setup_time_valid",
        ),
        sa.CheckConstraint(
            "piece_time IS NULL OR (piece_time >= 0 AND piece_time <> 'NaN'::numeric)",
            name="ck_route_operations_piece_time_valid",
        ),
        sa.CheckConstraint(
            "lead_time IS NULL OR (lead_time >= 0 AND lead_time <> 'NaN'::numeric)",
            name="ck_route_operations_lead_time_valid",
        ),
        sa.CheckConstraint(
            "resource_product_id IS NULL OR resource_product_id <> product_id",
            name="ck_route_operations_not_self_resource",
        ),
        sa.CheckConstraint(
            "kind <> 'production' OR ("
            "operation_class_id IS NOT NULL AND grc_id IS NOT NULL AND "
            "profession_id IS NOT NULL AND qualification_id IS NOT NULL AND "
            "setup_time IS NOT NULL AND piece_time IS NOT NULL AND "
            "lead_time IS NULL AND resource_product_id IS NULL"
            ")",
            name="ck_route_operations_production_fields",
        ),
        sa.CheckConstraint(
            "kind <> 'purchase' OR ("
            "resource_product_id IS NOT NULL AND operation_class_id IS NULL AND "
            "grc_id IS NULL AND profession_id IS NULL AND qualification_id IS NULL AND "
            "setup_time IS NULL AND piece_time IS NULL"
            ")",
            name="ck_route_operations_purchase_fields",
        ),
    )
    op.create_table(
        "operation_inputs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("out_operation_id", sa.Integer(), sa.ForeignKey(
            "route_operations.id", ondelete="CASCADE", name="fk_operation_inputs_out_id",
        ), nullable=False),
        sa.Column("in_operation_id", sa.Integer(), sa.ForeignKey(
            "route_operations.id", ondelete="RESTRICT", name="fk_operation_inputs_in_id",
        ), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("for_quantity", sa.Numeric(18, 6), nullable=False, server_default="1"),
        sa.Column("unit_id", sa.Integer(), sa.ForeignKey(
            "measurement_units.id", ondelete="RESTRICT", name="fk_operation_inputs_unit_id",
        ), nullable=False),
        sa.UniqueConstraint("out_operation_id", "in_operation_id", name="uq_operation_inputs_pair"),
        sa.CheckConstraint("out_operation_id <> in_operation_id", name="ck_operation_inputs_not_self"),
        sa.CheckConstraint(
            "quantity > 0 AND quantity <> 'NaN'::numeric",
            name="ck_operation_inputs_quantity_valid",
        ),
        sa.CheckConstraint(
            "for_quantity > 0 AND for_quantity <> 'NaN'::numeric",
            name="ck_operation_inputs_for_quantity_valid",
        ),
    )
    op.create_index("ix_operation_inputs_in_operation_id", "operation_inputs", ["in_operation_id"])
    op.create_table(
        "operation_resources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("route_operation_id", sa.Integer(), sa.ForeignKey(
            "route_operations.id", ondelete="CASCADE", name="fk_operation_resources_route_operation_id",
        ), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey(
            "products.id", ondelete="RESTRICT", name="fk_operation_resources_product_id",
        ), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 6), nullable=False, server_default="1"),
        sa.Column("note", sa.String(1000)),
        sa.CheckConstraint(
            "quantity > 0 AND quantity <> 'NaN'::numeric",
            name="ck_operation_resources_quantity_valid",
        ),
    )

    script = Path(__file__).resolve().parents[1] / "sql" / "0014_route_technology.sql"
    for statement in script.read_text(encoding="utf-8").split("-- statement\n"):
        if statement.strip():
            op.execute(sa.text(statement))


def downgrade() -> None:
    op.drop_table("operation_resources")
    op.drop_table("operation_inputs")
    op.drop_table("route_operations")
    for signature in [
        "mispris_guard_operation_input()",
        "mispris_validate_changed_route()",
        "mispris_validate_route()",
    ]:
        op.execute(sa.text(f"DROP FUNCTION {signature}"))
