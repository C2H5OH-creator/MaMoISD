from sqlalchemy import (
    BigInteger,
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
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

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
    Column("status", String(10), nullable=False, server_default="draft"),
    Column("product_kind", String(20), nullable=False, server_default="component"),
    Column("typical_process_id", Integer, ForeignKey(
        "typical_processes.id", ondelete="RESTRICT", name="fk_products_typical_process_id",
    )),
    CheckConstraint("price >= 0", name="ck_products_price_non_negative"),
    CheckConstraint("quantity >= 0", name="ck_products_quantity_non_negative"),
)

product_versions_table = Table(
    "product_versions",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("product_id", Integer, ForeignKey(
        "products.id", ondelete="RESTRICT", name="fk_product_versions_product_id",
    ), nullable=False),
    Column("version_number", Integer, nullable=False),
    Column("status", String(10), nullable=False, server_default="draft"),
    Column("created_at", DateTime, nullable=False, server_default=func.now()),
    Column("approved_at", DateTime),
    Column("base_version_id", Integer, ForeignKey(
        "product_versions.id", ondelete="RESTRICT", name="fk_product_versions_base_version_id",
    )),
    Column("source_version_id", Integer, ForeignKey(
        "product_versions.id", ondelete="RESTRICT", name="fk_product_versions_source_version_id",
    )),
    Column("snapshot", JSONB),
    CheckConstraint("source_version_id IS NULL OR source_version_id <> id", name="ck_product_versions_not_own_source"),
    CheckConstraint("(status='draft' AND snapshot IS NULL) OR (status='approved' AND snapshot IS NOT NULL AND jsonb_typeof(snapshot)='object')", name="ck_product_versions_snapshot_status"),
    UniqueConstraint("product_id", "version_number", name="uq_product_versions_product_number"),
    CheckConstraint("version_number >= 1", name="ck_product_versions_number_positive"),
    CheckConstraint("status IN ('draft','approved')", name="ck_product_versions_status"),
    CheckConstraint(
        "(status = 'draft' AND approved_at IS NULL) OR "
        "(status = 'approved' AND approved_at IS NOT NULL)",
        name="ck_product_versions_approval_timestamp",
    ),
    CheckConstraint(
        "base_version_id IS NULL OR base_version_id <> id",
        name="ck_product_versions_not_own_base",
    ),
)
Index("ix_product_versions_source_version_id", product_versions_table.c.source_version_id)
Index("ix_product_versions_product_id", product_versions_table.c.product_id)
Index("ix_product_versions_base_version_id", product_versions_table.c.base_version_id)

bom_items_table = Table(
    "bom_items",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("parent_version_id", Integer, ForeignKey(
        "product_versions.id", ondelete="CASCADE", name="fk_bom_items_parent_version_id",
    ), nullable=False),
    Column("component_version_id", Integer, ForeignKey(
        "product_versions.id", ondelete="RESTRICT", name="fk_bom_items_component_version_id",
    ), nullable=False),
    Column("quantity", Numeric(18, 6), nullable=False),
    Column("for_quantity", Numeric(18, 6), nullable=False, server_default="1"),
    Column("unit_id", Integer, ForeignKey(
        "measurement_units.id", ondelete="RESTRICT", name="fk_bom_items_unit_id",
    ), nullable=False),
    Column("position", Integer, nullable=False, server_default="0"),
    Column("is_base", Boolean, nullable=False, server_default="false"),
    UniqueConstraint(
        "parent_version_id", "component_version_id", name="uq_bom_items_parent_component",
    ),
    UniqueConstraint("parent_version_id", "position", name="uq_bom_items_parent_position"),
    CheckConstraint("parent_version_id <> component_version_id", name="ck_bom_items_not_self"),
    CheckConstraint(
        "quantity > 0 AND quantity <> 'NaN'::numeric",
        name="ck_bom_items_quantity_positive_finite",
    ),
    CheckConstraint(
        "for_quantity > 0 AND for_quantity <> 'NaN'::numeric",
        name="ck_bom_items_for_quantity_positive_finite",
    ),
    CheckConstraint("position >= 0", name="ck_bom_items_position_non_negative"),
)
Index(
    "ix_bom_items_parent_position",
    bom_items_table.c.parent_version_id,
    bom_items_table.c.position,
)
Index("ix_bom_items_component_version_id", bom_items_table.c.component_version_id)

specification_changes_table = Table(
    "specification_changes",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("product_version_id", Integer, ForeignKey(
        "product_versions.id", ondelete="CASCADE", name="fk_specification_changes_version_id",
    ), nullable=False),
    Column("description", Text, nullable=False),
    Column("reason", Text, nullable=False),
    Column("operations", JSONB, nullable=False, server_default=func.jsonb_build_array()),
    Column("created_at", DateTime, nullable=False, server_default=func.now()),
    CheckConstraint(
        "btrim(description) <> '' AND btrim(reason) <> ''",
        name="ck_specification_changes_text_not_blank",
    ),
    CheckConstraint(
        "jsonb_typeof(operations) = 'array'", name="ck_specification_changes_operations_array",
    ),
)
Index(
    "ix_specification_changes_version_created",
    specification_changes_table.c.product_version_id,
    specification_changes_table.c.created_at,
)

enumerations_table = Table(
    "enumerations",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String(255), nullable=False),
    Column("description", String(1000)),
    Column("created_at", DateTime, nullable=False, server_default=func.now()),
    Column("updated_at", DateTime, nullable=False, server_default=func.now()),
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
    UniqueConstraint("enum_id", "child_enum_id", name="uq_enumeration_values_enum_child"),
)

measurement_units_table = Table(
    "measurement_units",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("full_name", String(255), nullable=False),
    Column("short_name", String(50), nullable=False),
    Column("description", String(1000)),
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

# Ограничения и индексы ревизии 0003. Имена совпадают с миграцией.
for table, name, expressions, predicate in [
    (categories_table, "uq_categories_parent_name_lower", [categories_table.c.parent_id, func.lower(func.btrim(categories_table.c.name))], None),
    (products_table, "uq_products_category_name_lower", [products_table.c.category_id, func.lower(func.btrim(products_table.c.name))], None),
    (parameters_table, "uq_parameters_code_lower", [func.lower(func.btrim(parameters_table.c.code))], None),
    (enumerations_table, "uq_enumerations_name_lower", [func.lower(func.btrim(enumerations_table.c.name))], None),
    (measurement_units_table, "uq_measurement_units_full_name_lower", [func.lower(func.btrim(measurement_units_table.c.full_name))], None),
    (measurement_units_table, "uq_measurement_units_short_name_trim", [func.btrim(measurement_units_table.c.short_name)], None),
    (enumeration_values_table, "uq_enumeration_values_enum_value_lower", [enumeration_values_table.c.enum_id, func.lower(func.btrim(enumeration_values_table.c.value))], enumeration_values_table.c.item_type == "value"),
]:
    Index(name, *expressions, unique=True, postgresql_where=predicate)
Index("uq_categories_single_root", categories_table.c.parent_id, unique=True,
      postgresql_where=categories_table.c.parent_id.is_(None), postgresql_nulls_not_distinct=True)

Index("ix_products_name_lower_id", func.lower(func.btrim(products_table.c.name)), products_table.c.id)
Index("ix_products_category_price_id", products_table.c.category_id, products_table.c.price, products_table.c.id)
for name, value_column in [
    ("ix_product_search_int", product_parameter_values_table.c.val_int),
    ("ix_product_search_real", product_parameter_values_table.c.val_real),
    ("ix_product_search_datetime", product_parameter_values_table.c.val_datetime),
    ("ix_product_search_enum", product_parameter_values_table.c.enum_value_id),
]:
    Index(name, product_parameter_values_table.c.parameter_id, value_column, product_parameter_values_table.c.product_id)

for table, name, expression in [
    (categories_table, "ck_categories_name_not_blank", "btrim(name) <> ''"),
    (products_table, "ck_products_name_not_blank", "btrim(name) <> ''"),
    (products_table, "ck_products_price_finite", "price <> 'NaN'::numeric"),
    (products_table, "ck_products_status", "status IN ('draft','active')"),
    (products_table, "ck_products_product_kind", "product_kind IN ('material','part','component','assembly','complex','service')"),
    (parameters_table, "ck_parameters_text_not_blank", "btrim(code) <> '' AND btrim(name) <> ''"),
    (enumerations_table, "ck_enumerations_name_not_blank", "btrim(name) <> ''"),
    (enumeration_values_table, "ck_enumeration_values_value_not_blank", "item_type <> 'value' OR btrim(value) <> ''"),
    (measurement_units_table, "ck_measurement_units_text_not_blank", "btrim(full_name) <> '' AND btrim(short_name) <> ''"),
    (category_parameters_table, "ck_category_parameters_bounds_finite", "min_value IS DISTINCT FROM 'NaN'::numeric AND max_value IS DISTINCT FROM 'NaN'::numeric"),
    (product_parameter_values_table, "ck_product_parameter_values_real_finite", "val_real IS DISTINCT FROM 'NaN'::numeric"),
]:
    table.append_constraint(CheckConstraint(expression, name=name))

catalog_write_guard_table = Table(
    "catalog_write_guard", metadata,
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column("revision", BigInteger, nullable=False, server_default="0"),
    CheckConstraint("id = 1", name="ck_catalog_write_guard_singleton"),
)

configuration_templates_table = Table(
    "configuration_templates", metadata,
    Column("id",Integer,primary_key=True),
    Column("product_version_id",Integer,ForeignKey("product_versions.id",ondelete="RESTRICT",name="fk_configuration_templates_version"),nullable=False),
    Column("name",String(255),nullable=False),
    Column("parameters",JSONB,nullable=False),
    Column("rules",JSONB,nullable=False,server_default=func.jsonb_build_array()),
    Column("created_at",DateTime,nullable=False,server_default=func.now()),
    CheckConstraint("btrim(name)<>''",name="ck_configuration_templates_name"),
    CheckConstraint("jsonb_typeof(parameters)='array' AND jsonb_typeof(rules)='array'",name="ck_configuration_templates_arrays"),
)
Index("uq_configuration_templates_version_name",configuration_templates_table.c.product_version_id,func.lower(func.btrim(configuration_templates_table.c.name)),unique=True)

configuration_variants_table = Table(
    "configuration_variants",metadata,
    Column("id",Integer,primary_key=True),
    Column("template_id",Integer,ForeignKey("configuration_templates.id",ondelete="RESTRICT",name="fk_configuration_variants_template"),nullable=False),
    Column("name",String(255),nullable=False),
    Column("configuration",JSONB,nullable=False),
    Column("snapshot",JSONB,nullable=False),
    Column("created_at",DateTime,nullable=False,server_default=func.now()),
    CheckConstraint("btrim(name)<>''",name="ck_configuration_variants_name"),
    CheckConstraint("jsonb_typeof(configuration)='object' AND jsonb_typeof(snapshot)='object'",name="ck_configuration_variants_objects"),
)
Index("uq_configuration_variants_template_name",configuration_variants_table.c.template_id,func.lower(func.btrim(configuration_variants_table.c.name)),unique=True)

orders_table = Table(
    "orders", metadata,
    Column("id", Integer, primary_key=True),
    Column("product_id", Integer, ForeignKey("products.id", ondelete="RESTRICT", name="fk_orders_product"), nullable=False),
    Column("variant_id", Integer, ForeignKey("configuration_variants.id", ondelete="RESTRICT", name="fk_orders_variant"), nullable=False),
    Column("quantity", Numeric(18, 6), nullable=False),
    Column("created_at", DateTime, nullable=False, server_default=func.now()),
    CheckConstraint("quantity > 0 AND quantity <> 'NaN'::numeric", name="ck_orders_quantity"),
)
Index("ix_orders_product_id_id", orders_table.c.product_id, orders_table.c.id)

# Справочники маршрутной технологии (ревизия 0013).
departments_table = Table(
    "departments",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("code", String(64), nullable=False),
    Column("name", String(255), nullable=False),
    Column("description", String(1000)),
    CheckConstraint("btrim(code) <> ''", name="ck_departments_code_not_blank"),
    CheckConstraint("btrim(name) <> ''", name="ck_departments_name_not_blank"),
)
Index("uq_departments_code_lower", func.lower(departments_table.c.code), unique=True)

grcs_table = Table(
    "grcs",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("code", String(64), nullable=False),
    Column("name", String(255), nullable=False),
    Column("department_id", Integer, ForeignKey(
        "departments.id", ondelete="RESTRICT", name="fk_grcs_department_id",
    )),
    Column("description", String(1000)),
    CheckConstraint("btrim(code) <> ''", name="ck_grcs_code_not_blank"),
    CheckConstraint("btrim(name) <> ''", name="ck_grcs_name_not_blank"),
)
Index("uq_grcs_code_lower", func.lower(grcs_table.c.code), unique=True)

professions_table = Table(
    "professions",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("code", String(64), nullable=False),
    Column("name", String(255), nullable=False),
    Column("description", String(1000)),
    CheckConstraint("btrim(code) <> ''", name="ck_professions_code_not_blank"),
    CheckConstraint("btrim(name) <> ''", name="ck_professions_name_not_blank"),
)
Index("uq_professions_code_lower", func.lower(professions_table.c.code), unique=True)

profession_rates_table = Table(
    "profession_rates",
    metadata,
    Column(
        "profession_id",
        Integer,
        ForeignKey("professions.id", ondelete="CASCADE", name="fk_profession_rates_profession_id"),
        primary_key=True,
    ),
    Column(
        "qualification_id",
        Integer,
        ForeignKey("enumeration_values.id", ondelete="RESTRICT", name="fk_profession_rates_qualification_id"),
        primary_key=True,
    ),
    Column("hourly_rate", Numeric(12, 2), nullable=False),
    CheckConstraint("hourly_rate >= 0", name="ck_profession_rates_rate_non_negative"),
)

operation_classes_table = Table(
    "operation_classes",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("code", String(64), nullable=False),
    Column("name", String(255), nullable=False),
    Column("parent_id", Integer, ForeignKey(
        "operation_classes.id", ondelete="RESTRICT", name="fk_operation_classes_parent_id",
    )),
    Column("description", String(1000)),
    CheckConstraint("btrim(code) <> ''", name="ck_operation_classes_code_not_blank"),
    CheckConstraint("btrim(name) <> ''", name="ck_operation_classes_name_not_blank"),
)
Index("uq_operation_classes_code_lower", func.lower(operation_classes_table.c.code), unique=True)

# Маршрутная технология: маршрут изделия, входные ресурсы, оснастка (ревизия 0014).
route_operations_table = Table(
    "route_operations",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("product_id", Integer, ForeignKey(
        "products.id", ondelete="RESTRICT", name="fk_route_operations_product_id",
    ), nullable=False),
    Column("kind", String(20), nullable=False),
    Column("position", Integer, nullable=False),
    Column("name", String(255)),
    Column("operation_class_id", Integer, ForeignKey(
        "operation_classes.id", ondelete="RESTRICT", name="fk_route_operations_operation_class_id",
    )),
    Column("grc_id", Integer, ForeignKey(
        "grcs.id", ondelete="RESTRICT", name="fk_route_operations_grc_id",
    )),
    Column("profession_id", Integer, ForeignKey(
        "professions.id", ondelete="RESTRICT", name="fk_route_operations_profession_id",
    )),
    Column("qualification_id", Integer, ForeignKey(
        "enumeration_values.id", ondelete="RESTRICT", name="fk_route_operations_qualification_id",
    )),
    Column("setup_time", Numeric(18, 6)),
    Column("piece_time", Numeric(18, 6)),
    Column("lead_time", Numeric(18, 6)),
    Column("resource_product_id", Integer, ForeignKey(
        "products.id", ondelete="RESTRICT", name="fk_route_operations_resource_product_id",
    )),
    Column("service_product_id", Integer, ForeignKey(
        "products.id", ondelete="RESTRICT", name="fk_route_operations_service_product_id",
    )),
    Column("created_at", DateTime, nullable=False, server_default=func.now()),
    UniqueConstraint("product_id", "position", name="uq_route_operations_product_position"),
    CheckConstraint("kind IN ('production','purchase')", name="ck_route_operations_kind"),
    CheckConstraint("position >= 0", name="ck_route_operations_position_non_negative"),
    CheckConstraint(
        "setup_time IS NULL OR (setup_time >= 0 AND setup_time <> 'NaN'::numeric)",
        name="ck_route_operations_setup_time_valid",
    ),
    CheckConstraint(
        "piece_time IS NULL OR (piece_time >= 0 AND piece_time <> 'NaN'::numeric)",
        name="ck_route_operations_piece_time_valid",
    ),
    CheckConstraint(
        "lead_time IS NULL OR (lead_time >= 0 AND lead_time <> 'NaN'::numeric)",
        name="ck_route_operations_lead_time_valid",
    ),
    CheckConstraint(
        "resource_product_id IS NULL OR resource_product_id <> product_id",
        name="ck_route_operations_not_self_resource",
    ),
    CheckConstraint(
        "kind <> 'production' OR ("
        "operation_class_id IS NOT NULL AND grc_id IS NOT NULL AND "
        "profession_id IS NOT NULL AND qualification_id IS NOT NULL AND "
        "setup_time IS NOT NULL AND piece_time IS NOT NULL AND "
        "lead_time IS NULL AND resource_product_id IS NULL"
        ")",
        name="ck_route_operations_production_fields",
    ),
    CheckConstraint(
        "kind <> 'purchase' OR ("
        "resource_product_id IS NOT NULL AND operation_class_id IS NULL AND "
        "grc_id IS NULL AND profession_id IS NULL AND qualification_id IS NULL AND "
        "setup_time IS NULL AND piece_time IS NULL"
        ")",
        name="ck_route_operations_purchase_fields",
    ),
)

operation_inputs_table = Table(
    "operation_inputs",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("out_operation_id", Integer, ForeignKey(
        "route_operations.id", ondelete="CASCADE", name="fk_operation_inputs_out_id",
    ), nullable=False),
    Column("in_operation_id", Integer, ForeignKey(
        "route_operations.id", ondelete="RESTRICT", name="fk_operation_inputs_in_id",
    ), nullable=False),
    Column("quantity", Numeric(18, 6), nullable=False),
    Column("for_quantity", Numeric(18, 6), nullable=False, server_default="1"),
    Column("unit_id", Integer, ForeignKey(
        "measurement_units.id", ondelete="RESTRICT", name="fk_operation_inputs_unit_id",
    ), nullable=False),
    UniqueConstraint("out_operation_id", "in_operation_id", name="uq_operation_inputs_pair"),
    CheckConstraint("out_operation_id <> in_operation_id", name="ck_operation_inputs_not_self"),
    CheckConstraint(
        "quantity > 0 AND quantity <> 'NaN'::numeric",
        name="ck_operation_inputs_quantity_valid",
    ),
    CheckConstraint(
        "for_quantity > 0 AND for_quantity <> 'NaN'::numeric",
        name="ck_operation_inputs_for_quantity_valid",
    ),
)
Index("ix_operation_inputs_in_operation_id", operation_inputs_table.c.in_operation_id)

operation_resources_table = Table(
    "operation_resources",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("route_operation_id", Integer, ForeignKey(
        "route_operations.id", ondelete="CASCADE", name="fk_operation_resources_route_operation_id",
    ), nullable=False),
    Column("product_id", Integer, ForeignKey(
        "products.id", ondelete="RESTRICT", name="fk_operation_resources_product_id",
    ), nullable=False),
    Column("quantity", Numeric(18, 6), nullable=False, server_default="1"),
    Column("note", String(1000)),
    CheckConstraint(
        "quantity > 0 AND quantity <> 'NaN'::numeric",
        name="ck_operation_resources_quantity_valid",
    ),
)

# Типовые техпроцессы (ревизия 0015): неизменяемый шаблон операций и ресурсов-формул.
typical_processes_table = Table(
    "typical_processes",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("code", String(64), nullable=False),
    Column("name", String(255), nullable=False),
    Column("description", String(1000)),
    CheckConstraint("btrim(code) <> ''", name="ck_typical_processes_code_not_blank"),
    CheckConstraint("btrim(name) <> ''", name="ck_typical_processes_name_not_blank"),
)
Index("uq_typical_processes_code_lower", func.lower(typical_processes_table.c.code), unique=True)

typical_process_operations_table = Table(
    "typical_process_operations",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("typical_process_id", Integer, ForeignKey(
        "typical_processes.id", ondelete="CASCADE", name="fk_tp_operations_process_id",
    ), nullable=False),
    Column("position", Integer, nullable=False),
    Column("operation_class_id", Integer, ForeignKey(
        "operation_classes.id", ondelete="RESTRICT", name="fk_tp_operations_operation_class_id",
    ), nullable=False),
    Column("grc_id", Integer, ForeignKey(
        "grcs.id", ondelete="RESTRICT", name="fk_tp_operations_grc_id",
    ), nullable=False),
    Column("profession_id", Integer, ForeignKey(
        "professions.id", ondelete="RESTRICT", name="fk_tp_operations_profession_id",
    ), nullable=False),
    Column("qualification_id", Integer, ForeignKey(
        "enumeration_values.id", ondelete="RESTRICT", name="fk_tp_operations_qualification_id",
    ), nullable=False),
    Column("setup_time", Numeric(18, 6), nullable=False),
    Column("piece_time_base", Numeric(18, 6), nullable=False),
    Column("piece_time_coef", Numeric(18, 6), nullable=False, server_default="0"),
    Column("piece_time_parameter_id", Integer, ForeignKey(
        "parameters.id", ondelete="RESTRICT", name="fk_tp_operations_piece_time_parameter_id",
    )),
    UniqueConstraint("typical_process_id", "position", name="uq_tp_operations_process_position"),
    CheckConstraint("position >= 0", name="ck_tp_operations_position_non_negative"),
    CheckConstraint(
        "setup_time >= 0 AND setup_time <> 'NaN'::numeric",
        name="ck_tp_operations_setup_time_valid",
    ),
    CheckConstraint(
        "piece_time_base >= 0 AND piece_time_base <> 'NaN'::numeric",
        name="ck_tp_operations_piece_time_base_valid",
    ),
    CheckConstraint(
        "piece_time_coef >= 0 AND piece_time_coef <> 'NaN'::numeric",
        name="ck_tp_operations_piece_time_coef_valid",
    ),
)

typical_process_resources_table = Table(
    "typical_process_resources",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("tp_operation_id", Integer, ForeignKey(
        "typical_process_operations.id", ondelete="CASCADE", name="fk_tp_resources_operation_id",
    ), nullable=False),
    Column("product_id", Integer, ForeignKey(
        "products.id", ondelete="RESTRICT", name="fk_tp_resources_product_id",
    ), nullable=False),
    Column("unit_id", Integer, ForeignKey(
        "measurement_units.id", ondelete="RESTRICT", name="fk_tp_resources_unit_id",
    ), nullable=False),
    Column("quantity_base", Numeric(18, 6), nullable=False),
    Column("quantity_coef", Numeric(18, 6), nullable=False, server_default="0"),
    Column("parameter_id", Integer, ForeignKey(
        "parameters.id", ondelete="RESTRICT", name="fk_tp_resources_parameter_id",
    )),
    CheckConstraint(
        "quantity_base > 0 AND quantity_base <> 'NaN'::numeric",
        name="ck_tp_resources_quantity_base_valid",
    ),
    CheckConstraint(
        "quantity_coef >= 0 AND quantity_coef <> 'NaN'::numeric",
        name="ck_tp_resources_quantity_coef_valid",
    ),
)
