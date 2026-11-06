"""Метаданные категорий и независимые назначения параметров."""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("categories", sa.Column("code", sa.String(64)))
    op.add_column("categories", sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("categories", sa.Column("quantity_unit_id", sa.Integer()))
    op.execute(sa.text(
        "UPDATE categories SET code = CASE WHEN parent_id IS NULL THEN 'ROOT' ELSE 'CAT-' || id END"
    ))
    op.execute(sa.text(
        "WITH ordered AS (SELECT id, row_number() OVER (PARTITION BY parent_id ORDER BY name, id) - 1 AS position FROM categories) "
        "UPDATE categories c SET sort_order = o.position FROM ordered o WHERE c.id = o.id"
    ))
    op.alter_column("categories", "code", nullable=False)
    op.create_index("uq_categories_code_lower", "categories", [sa.text("lower(code)")], unique=True)
    op.create_check_constraint("ck_categories_code_not_blank", "categories", "btrim(code) <> ''")
    op.create_check_constraint("ck_categories_sort_order_non_negative", "categories", "sort_order >= 0")
    op.create_foreign_key("fk_categories_quantity_unit_id", "categories", "measurement_units", ["quantity_unit_id"], ["id"], ondelete="RESTRICT")

    op.drop_column("category_parameters", "source_category_id")
    op.drop_constraint("ck_category_parameters_is_inherited_bool", "category_parameters", type_="check")
    op.drop_column("category_parameters", "is_inherited")
    op.drop_constraint("ck_category_parameters_is_required_bool", "category_parameters", type_="check")
    op.alter_column("category_parameters", "is_required", server_default=None)
    op.alter_column("category_parameters", "is_required", type_=sa.Boolean(), postgresql_using="is_required::boolean", server_default=sa.false())


def downgrade() -> None:
    op.alter_column("category_parameters", "is_required", server_default=None)
    op.alter_column("category_parameters", "is_required", type_=sa.Integer(), postgresql_using="is_required::integer", server_default="0")
    op.create_check_constraint("ck_category_parameters_is_required_bool", "category_parameters", "is_required IN (0, 1)")
    # Удалённое происхождение копий восстановить нельзя; назначения остаются локальными.
    op.add_column("category_parameters", sa.Column("is_inherited", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("category_parameters", sa.Column("source_category_id", sa.Integer()))
    op.create_check_constraint("ck_category_parameters_is_inherited_bool", "category_parameters", "is_inherited IN (0, 1)")
    op.create_foreign_key("category_parameters_source_category_id_fkey", "category_parameters", "categories", ["source_category_id"], ["id"], ondelete="SET NULL")
    op.drop_constraint("fk_categories_quantity_unit_id", "categories", type_="foreignkey")
    op.drop_constraint("ck_categories_sort_order_non_negative", "categories", type_="check")
    op.drop_constraint("ck_categories_code_not_blank", "categories", type_="check")
    op.drop_index("uq_categories_code_lower", table_name="categories")
    op.drop_column("categories", "quantity_unit_id")
    op.drop_column("categories", "sort_order")
    op.drop_column("categories", "code")
