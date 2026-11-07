"""Индексы SQL-поиска и пакетной выдачи изделий."""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

INDEXES = [
    ("ix_products_name_lower_id", "products", "lower(btrim(name)), id"),
    ("ix_products_category_price_id", "products", "category_id, price, id"),
    ("ix_product_search_int", "product_parameter_values", "parameter_id, val_int, product_id"),
    ("ix_product_search_real", "product_parameter_values", "parameter_id, val_real, product_id"),
    ("ix_product_search_datetime", "product_parameter_values", "parameter_id, val_datetime, product_id"),
    ("ix_product_search_enum", "product_parameter_values", "parameter_id, enum_value_id, product_id"),
]


def upgrade() -> None:
    for name, table, columns in INDEXES:
        op.execute(f"CREATE INDEX {name} ON {table} ({columns})")


def downgrade() -> None:
    for name, _, _ in reversed(INDEXES):
        op.drop_index(name)
