"""Версии изделий, иерархические спецификации и история изменений."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Существующий час с сокращением «ч» сохраняется без переименования.
    op.execute("""
        DO $$ BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM measurement_units WHERE btrim(short_name) = 'ч'
            ) THEN
                INSERT INTO measurement_units(full_name,short_name,description)
                VALUES ('Часы','ч','Трудозатраты на сборку, настройку и тестирование');
            END IF;
        END $$;
    """)
    op.add_column(
        "products",
        sa.Column("product_kind", sa.String(20), nullable=False, server_default="component"),
    )
    op.create_check_constraint(
        "ck_products_product_kind",
        "products",
        "product_kind IN ('material','part','component','assembly','complex','service')",
    )
    op.create_table(
        "product_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey(
            "products.id", ondelete="RESTRICT", name="fk_product_versions_product_id",
        ), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("approved_at", sa.DateTime()),
        sa.Column("base_version_id", sa.Integer(), sa.ForeignKey(
            "product_versions.id", ondelete="RESTRICT", name="fk_product_versions_base_version_id",
        )),
        sa.UniqueConstraint("product_id", "version_number", name="uq_product_versions_product_number"),
        sa.CheckConstraint("version_number >= 1", name="ck_product_versions_number_positive"),
        sa.CheckConstraint("status IN ('draft','approved')", name="ck_product_versions_status"),
        sa.CheckConstraint(
            "(status = 'draft' AND approved_at IS NULL) OR "
            "(status = 'approved' AND approved_at IS NOT NULL)",
            name="ck_product_versions_approval_timestamp",
        ),
        sa.CheckConstraint(
            "base_version_id IS NULL OR base_version_id <> id",
            name="ck_product_versions_not_own_base",
        ),
    )
    op.create_index("ix_product_versions_product_id", "product_versions", ["product_id"])
    op.create_index("ix_product_versions_base_version_id", "product_versions", ["base_version_id"])
    op.create_table(
        "bom_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("parent_version_id", sa.Integer(), sa.ForeignKey(
            "product_versions.id", ondelete="CASCADE", name="fk_bom_items_parent_version_id",
        ), nullable=False),
        sa.Column("component_version_id", sa.Integer(), sa.ForeignKey(
            "product_versions.id", ondelete="RESTRICT", name="fk_bom_items_component_version_id",
        ), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("for_quantity", sa.Numeric(18, 6), nullable=False, server_default="1"),
        sa.Column("unit_id", sa.Integer(), sa.ForeignKey(
            "measurement_units.id", ondelete="RESTRICT", name="fk_bom_items_unit_id",
        ), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_base", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint(
            "parent_version_id", "component_version_id", name="uq_bom_items_parent_component",
        ),
        sa.UniqueConstraint("parent_version_id", "position", name="uq_bom_items_parent_position"),
        sa.CheckConstraint(
            "parent_version_id <> component_version_id", name="ck_bom_items_not_self",
        ),
        sa.CheckConstraint(
            "quantity > 0 AND quantity <> 'NaN'::numeric",
            name="ck_bom_items_quantity_positive_finite",
        ),
        sa.CheckConstraint(
            "for_quantity > 0 AND for_quantity <> 'NaN'::numeric",
            name="ck_bom_items_for_quantity_positive_finite",
        ),
        sa.CheckConstraint("position >= 0", name="ck_bom_items_position_non_negative"),
    )
    op.create_index(
        "ix_bom_items_parent_position", "bom_items", ["parent_version_id", "position"],
    )
    op.create_index("ix_bom_items_component_version_id", "bom_items", ["component_version_id"])
    op.create_table(
        "specification_changes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_version_id", sa.Integer(), sa.ForeignKey(
            "product_versions.id", ondelete="CASCADE", name="fk_specification_changes_version_id",
        ), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("operations", JSONB(), nullable=False, server_default=sa.func.jsonb_build_array()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "btrim(description) <> '' AND btrim(reason) <> ''",
            name="ck_specification_changes_text_not_blank",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(operations) = 'array'", name="ck_specification_changes_operations_array",
        ),
    )
    op.create_index(
        "ix_specification_changes_version_created",
        "specification_changes",
        ["product_version_id", "created_at"],
    )


def downgrade() -> None:
    # Час оставляем: единица могла существовать раньше или использоваться каталогом.
    op.drop_table("specification_changes")
    op.drop_table("bom_items")
    op.drop_table("product_versions")
    op.drop_constraint("ck_products_product_kind", "products", type_="check")
    op.drop_column("products", "product_kind")
