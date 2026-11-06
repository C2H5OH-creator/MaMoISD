from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Index,
    MetaData,
    Numeric,
    String,
    Table,
    UniqueConstraint,
    func,
)

metadata = MetaData()

categories_table = Table(
    "categories",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String(255), nullable=False),
    Column("parent_id", Integer, ForeignKey("categories.id", ondelete="RESTRICT")),
    Column("code", String(64), nullable=False),
    Column("sort_order", Integer, nullable=False, server_default="0"),
    Column("quantity_unit_id", Integer, ForeignKey("measurement_units.id", ondelete="RESTRICT", name="fk_categories_quantity_unit_id")),
    CheckConstraint("btrim(code) <> ''", name="ck_categories_code_not_blank"),
    CheckConstraint("sort_order >= 0", name="ck_categories_sort_order_non_negative"),
    UniqueConstraint("parent_id", "name", name="uq_categories_parent_name"),
)
Index("uq_categories_code_lower", func.lower(categories_table.c.code), unique=True)

products_table = Table(
    "products",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String(255), nullable=False),
    Column("category_id", Integer, ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False),
    Column("price", Numeric(12, 2), nullable=False),
    Column("quantity", Integer, nullable=False, server_default="0"),
    Column("description", String(1000)),
    CheckConstraint("price >= 0", name="ck_products_price_non_negative"),
    CheckConstraint("quantity >= 0", name="ck_products_quantity_non_negative"),
    UniqueConstraint("category_id", "name", name="uq_products_category_name"),
)

enumerations_table = Table(
    "enumerations",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String(255), nullable=False),
    Column("description", String(1000)),
    Column("created_at", DateTime, nullable=False, server_default=func.now()),
    Column("updated_at", DateTime, nullable=False, server_default=func.now()),
    UniqueConstraint("name", name="uq_enumerations_name"),
)

enumeration_values_table = Table(
    "enumeration_values",
    metadata,
    Column("id", Integer, primary_key=True),
    Column(
        "enum_id",
        Integer,
        ForeignKey(
            "enumerations.id",
            ondelete="CASCADE",
            name="fk_enumeration_values_enum_id",
        ),
        nullable=False,
    ),
    Column("item_type", String(20), nullable=False, server_default="value"),
    Column("value", String(255)),
    Column(
        "child_enum_id",
        Integer,
        ForeignKey(
            "enumerations.id",
            ondelete="CASCADE",
            name="fk_enumeration_values_child_enum_id",
        ),
    ),
    Column("priority", Integer, nullable=False, server_default="0"),
    Column("description", String(1000)),
    Column("created_at", DateTime, nullable=False, server_default=func.now()),
    Column("updated_at", DateTime, nullable=False, server_default=func.now()),
    CheckConstraint("priority >= 0", name="ck_enumeration_values_priority_non_negative"),
    CheckConstraint("item_type IN ('value', 'enum')", name="ck_enumeration_values_item_type"),
    CheckConstraint(
        "(item_type = 'value' AND value IS NOT NULL AND child_enum_id IS NULL) OR "
        "(item_type = 'enum' AND value IS NULL AND child_enum_id IS NOT NULL)",
        name="ck_enumeration_values_payload_by_type",
    ),
    CheckConstraint(
        "child_enum_id IS NULL OR enum_id <> child_enum_id",
        name="ck_enumeration_values_not_self_child",
    ),
    UniqueConstraint("enum_id", "value", name="uq_enumeration_values_enum_value"),
    UniqueConstraint("enum_id", "child_enum_id", name="uq_enumeration_values_enum_child"),
)

measurement_units_table = Table(
    "measurement_units",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("full_name", String(255), nullable=False),
    Column("short_name", String(50), nullable=False),
    Column("description", String(1000)),
    UniqueConstraint("full_name", name="uq_measurement_units_full_name"),
    UniqueConstraint("short_name", name="uq_measurement_units_short_name"),
)

parameters_table = Table(
    "parameters",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("code", String(255), nullable=False),
    Column("name", String(255), nullable=False),
    Column("description", String(1000)),
    Column("parameter_type", String(20), nullable=False),
    Column(
        "unit_id",
        Integer,
        ForeignKey(
            "measurement_units.id",
            ondelete="RESTRICT",
            name="fk_parameters_unit_id",
        ),
    ),
    Column(
        "enum_id",
        Integer,
        ForeignKey(
            "enumerations.id",
            ondelete="RESTRICT",
            name="fk_parameters_enum_id",
        ),
    ),
    CheckConstraint(
        "parameter_type IN ('integer', 'real', 'string', 'datetime', 'enum')",
        name="ck_parameters_type",
    ),
    CheckConstraint(
        "("
        "parameter_type = 'enum' AND enum_id IS NOT NULL AND unit_id IS NULL"
        ") OR ("
        "parameter_type IN ('integer', 'real') AND enum_id IS NULL"
        ") OR ("
        "parameter_type IN ('string', 'datetime') AND enum_id IS NULL AND unit_id IS NULL"
        ")",
        name="ck_parameters_type_references",
    ),
    UniqueConstraint("code", name="uq_parameters_code"),
)

category_parameters_table = Table(
    "category_parameters",
    metadata,
    Column("id", Integer, primary_key=True),
    Column(
        "category_id",
        Integer,
        ForeignKey("categories.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column(
        "parameter_id",
        Integer,
        ForeignKey("parameters.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column("priority", Integer, nullable=False, server_default="0"),
    Column("is_required", Boolean, nullable=False, server_default="false"),
    Column("min_value", Numeric(18, 6)),
    Column("max_value", Numeric(18, 6)),
    CheckConstraint("priority >= 0", name="ck_category_parameters_priority_non_negative"),
    CheckConstraint(
        "min_value IS NULL OR max_value IS NULL OR min_value <= max_value",
        name="ck_category_parameters_min_le_max",
    ),
    UniqueConstraint("category_id", "parameter_id", name="uq_category_parameters_category_parameter"),
)

product_parameter_values_table = Table(
    "product_parameter_values",
    metadata,
    Column("id", Integer, primary_key=True),
    Column(
        "product_id",
        Integer,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column(
        "parameter_id",
        Integer,
        ForeignKey("parameters.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column("val_real", Numeric(18, 6)),
    Column("val_int", Integer),
    Column("val_str", String(1000)),
    Column("val_datetime", DateTime),
    Column(
        "enum_value_id",
        Integer,
        ForeignKey("enumeration_values.id", ondelete="RESTRICT"),
    ),
    CheckConstraint(
        "("
        "(val_real IS NOT NULL)::int + "
        "(val_int IS NOT NULL)::int + "
        "(val_str IS NOT NULL)::int + "
        "(val_datetime IS NOT NULL)::int + "
        "(enum_value_id IS NOT NULL)::int"
        ") = 1",
        name="ck_product_parameter_values_exactly_one_value",
    ),
    UniqueConstraint("product_id", "parameter_id", name="uq_product_parameter_values_product_parameter"),
)

specifications_table = Table(
    "specifications",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String(255), nullable=False),
    Column("value", String(1000)),
    Column(
        "enum_value_id",
        Integer,
        ForeignKey(
            "enumeration_values.id",
            ondelete="RESTRICT",
            name="fk_specifications_enum_value_id",
        ),
    ),
    Column(
        "unit_id",
        Integer,
        ForeignKey(
            "measurement_units.id",
            ondelete="RESTRICT",
            name="fk_specifications_unit_id",
        ),
    ),
    Column("custom_unit_full_name", String(255)),
    Column("custom_unit_short_name", String(50)),
    CheckConstraint(
        "(value IS NOT NULL AND enum_value_id IS NULL) OR "
        "(value IS NULL AND enum_value_id IS NOT NULL)",
        name="ck_specifications_value_xor_enum_value_id",
    ),
    CheckConstraint(
        "(unit_id IS NULL) OR "
        "(custom_unit_full_name IS NULL AND custom_unit_short_name IS NULL)",
        name="ck_specifications_unit_id_xor_custom_unit",
    ),
    CheckConstraint(
        "(custom_unit_full_name IS NULL AND custom_unit_short_name IS NULL) OR "
        "(custom_unit_full_name IS NOT NULL AND custom_unit_short_name IS NOT NULL)",
        name="ck_specifications_custom_unit_complete",
    ),
    CheckConstraint(
        "enum_value_id IS NULL OR "
        "(unit_id IS NULL AND custom_unit_full_name IS NULL AND custom_unit_short_name IS NULL)",
        name="ck_specifications_enum_value_without_unit",
    ),
)

product_specifications_table = Table(
    "product_specifications",
    metadata,
    Column("product_id", Integer, ForeignKey("products.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "specification_id",
        Integer,
        ForeignKey("specifications.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)
