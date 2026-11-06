"""Исходная схема справочника до структурного рефакторинга."""

import sqlalchemy as sa
from alembic import context, op
from alembic.util import CommandError

from migrations.validation import validate_baseline

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def table_definitions():
    """Зафиксированный снимок; не импортировать текущую схему приложения."""
    return [
        ("categories", [
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('name', sa.String(255), nullable=False),
            sa.Column('parent_id', sa.Integer, sa.ForeignKey('categories.id', ondelete='RESTRICT')),
            sa.UniqueConstraint('parent_id', 'name', name='uq_categories_parent_name'),
        ]),
        ("measurement_units", [
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('full_name', sa.String(255), nullable=False),
            sa.Column('short_name', sa.String(50), nullable=False),
            sa.Column('description', sa.String(1000)),
            sa.UniqueConstraint('full_name', name='uq_measurement_units_full_name'),
            sa.UniqueConstraint('short_name', name='uq_measurement_units_short_name'),
        ]),
        ("enumerations", [
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('name', sa.String(255), nullable=False),
            sa.Column('description', sa.String(1000)),
            sa.Column('created_at', sa.DateTime, nullable=False, server_default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime, nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint('name', name='uq_enumerations_name'),
        ]),
        ("products", [
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('name', sa.String(255), nullable=False),
            sa.Column('category_id', sa.Integer, sa.ForeignKey('categories.id', ondelete='RESTRICT'), nullable=False),
            sa.Column('price', sa.Numeric(12, 2), nullable=False),
            sa.Column('quantity', sa.Integer, nullable=False, server_default='0'),
            sa.Column('description', sa.String(1000)),
            sa.CheckConstraint('price >= 0', name='ck_products_price_non_negative'),
            sa.CheckConstraint('quantity >= 0', name='ck_products_quantity_non_negative'),
            sa.UniqueConstraint('category_id', 'name', name='uq_products_category_name'),
        ]),
        ("enumeration_values", [
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('enum_id', sa.Integer, sa.ForeignKey('enumerations.id', ondelete='CASCADE', name='fk_enumeration_values_enum_id'), nullable=False),
            sa.Column('item_type', sa.String(20), nullable=False, server_default='value'),
            sa.Column('value', sa.String(255)),
            sa.Column('child_enum_id', sa.Integer, sa.ForeignKey('enumerations.id', ondelete='CASCADE', name='fk_enumeration_values_child_enum_id')),
            sa.Column('priority', sa.Integer, nullable=False, server_default='0'),
            sa.Column('description', sa.String(1000)),
            sa.Column('created_at', sa.DateTime, nullable=False, server_default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime, nullable=False, server_default=sa.func.now()),
            sa.CheckConstraint('priority >= 0', name='ck_enumeration_values_priority_non_negative'),
            sa.CheckConstraint("item_type IN ('value', 'enum')", name='ck_enumeration_values_item_type'),
            sa.CheckConstraint("(item_type = 'value' AND value IS NOT NULL AND child_enum_id IS NULL) OR (item_type = 'enum' AND value IS NULL AND child_enum_id IS NOT NULL)", name='ck_enumeration_values_payload_by_type'),
            sa.CheckConstraint('child_enum_id IS NULL OR enum_id <> child_enum_id', name='ck_enumeration_values_not_self_child'),
            sa.UniqueConstraint('enum_id', 'value', name='uq_enumeration_values_enum_value'),
            sa.UniqueConstraint('enum_id', 'child_enum_id', name='uq_enumeration_values_enum_child'),
        ]),
        ("parameters", [
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('code', sa.String(255), nullable=False),
            sa.Column('name', sa.String(255), nullable=False),
            sa.Column('description', sa.String(1000)),
            sa.Column('parameter_type', sa.String(20), nullable=False),
            sa.Column('unit_id', sa.Integer, sa.ForeignKey('measurement_units.id', ondelete='RESTRICT', name='fk_parameters_unit_id')),
            sa.Column('enum_id', sa.Integer, sa.ForeignKey('enumerations.id', ondelete='RESTRICT', name='fk_parameters_enum_id')),
            sa.CheckConstraint("parameter_type IN ('integer', 'real', 'string', 'datetime', 'enum')", name='ck_parameters_type'),
            sa.CheckConstraint("(parameter_type = 'enum' AND enum_id IS NOT NULL AND unit_id IS NULL) OR (parameter_type IN ('integer', 'real') AND enum_id IS NULL) OR (parameter_type IN ('string', 'datetime') AND enum_id IS NULL AND unit_id IS NULL)", name='ck_parameters_type_references'),
            sa.UniqueConstraint('code', name='uq_parameters_code'),
        ]),
        ("category_parameters", [
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('category_id', sa.Integer, sa.ForeignKey('categories.id', ondelete='CASCADE'), nullable=False),
            sa.Column('parameter_id', sa.Integer, sa.ForeignKey('parameters.id', ondelete='RESTRICT'), nullable=False),
            sa.Column('priority', sa.Integer, nullable=False, server_default='0'),
            sa.Column('is_required', sa.Integer, nullable=False, server_default='0'),
            sa.Column('is_inherited', sa.Integer, nullable=False, server_default='0'),
            sa.Column('source_category_id', sa.Integer, sa.ForeignKey('categories.id', ondelete='SET NULL')),
            sa.Column('min_value', sa.Numeric(18, 6)),
            sa.Column('max_value', sa.Numeric(18, 6)),
            sa.CheckConstraint('priority >= 0', name='ck_category_parameters_priority_non_negative'),
            sa.CheckConstraint('is_required IN (0, 1)', name='ck_category_parameters_is_required_bool'),
            sa.CheckConstraint('is_inherited IN (0, 1)', name='ck_category_parameters_is_inherited_bool'),
            sa.CheckConstraint('min_value IS NULL OR max_value IS NULL OR min_value <= max_value', name='ck_category_parameters_min_le_max'),
            sa.UniqueConstraint('category_id', 'parameter_id', name='uq_category_parameters_category_parameter'),
        ]),
        ("product_parameter_values", [
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('product_id', sa.Integer, sa.ForeignKey('products.id', ondelete='CASCADE'), nullable=False),
            sa.Column('parameter_id', sa.Integer, sa.ForeignKey('parameters.id', ondelete='RESTRICT'), nullable=False),
            sa.Column('val_real', sa.Numeric(18, 6)),
            sa.Column('val_int', sa.Integer),
            sa.Column('val_str', sa.String(1000)),
            sa.Column('val_datetime', sa.DateTime),
            sa.Column('enum_value_id', sa.Integer, sa.ForeignKey('enumeration_values.id', ondelete='RESTRICT')),
            sa.CheckConstraint('((val_real IS NOT NULL)::int + (val_int IS NOT NULL)::int + (val_str IS NOT NULL)::int + (val_datetime IS NOT NULL)::int + (enum_value_id IS NOT NULL)::int) = 1', name='ck_product_parameter_values_exactly_one_value'),
            sa.UniqueConstraint('product_id', 'parameter_id', name='uq_product_parameter_values_product_parameter'),
        ]),
        ("specifications", [
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('name', sa.String(255), nullable=False),
            sa.Column('value', sa.String(1000)),
            sa.Column('enum_value_id', sa.Integer, sa.ForeignKey('enumeration_values.id', ondelete='RESTRICT', name='fk_specifications_enum_value_id')),
            sa.Column('unit_id', sa.Integer, sa.ForeignKey('measurement_units.id', ondelete='RESTRICT', name='fk_specifications_unit_id')),
            sa.Column('custom_unit_full_name', sa.String(255)),
            sa.Column('custom_unit_short_name', sa.String(50)),
            sa.CheckConstraint('(value IS NOT NULL AND enum_value_id IS NULL) OR (value IS NULL AND enum_value_id IS NOT NULL)', name='ck_specifications_value_xor_enum_value_id'),
            sa.CheckConstraint('(unit_id IS NULL) OR (custom_unit_full_name IS NULL AND custom_unit_short_name IS NULL)', name='ck_specifications_unit_id_xor_custom_unit'),
            sa.CheckConstraint('(custom_unit_full_name IS NULL AND custom_unit_short_name IS NULL) OR (custom_unit_full_name IS NOT NULL AND custom_unit_short_name IS NOT NULL)', name='ck_specifications_custom_unit_complete'),
            sa.CheckConstraint('enum_value_id IS NULL OR (unit_id IS NULL AND custom_unit_full_name IS NULL AND custom_unit_short_name IS NULL)', name='ck_specifications_enum_value_without_unit'),
        ]),
        ("product_specifications", [
            sa.Column('product_id', sa.Integer, sa.ForeignKey('products.id', ondelete='CASCADE'), primary_key=True),
            sa.Column('specification_id', sa.Integer, sa.ForeignKey('specifications.id', ondelete='CASCADE'), primary_key=True),
        ]),
    ]


def baseline_metadata() -> sa.MetaData:
    metadata = sa.MetaData()
    for name, elements in table_definitions():
        sa.Table(name, metadata, *elements)
    return metadata


def upgrade() -> None:
    if not context.is_offline_mode():
        connection = op.get_bind()
        tables = set(sa.inspect(connection).get_table_names()) - {"alembic_version"}
        if tables:
            if context.get_x_argument(as_dictionary=True).get("adopt_existing") != "true":
                raise CommandError(
                    "БД уже содержит таблицы без истории Alembic. После резервного копирования "
                    "выполните: alembic -x adopt_existing=true upgrade head. "
                    "Существующая схема будет проверена без исправления данных."
                )
            validate_baseline(connection, baseline_metadata())
            return
    for name, elements in table_definitions():
        op.create_table(name, *elements)
    op.execute(sa.text(
        "INSERT INTO categories (name, parent_id) "
        "VALUES ('Комплектующие ПК и серверов', NULL)"
    ))


def downgrade() -> None:
    for name, _ in reversed(table_definitions()):
        op.drop_table(name)
