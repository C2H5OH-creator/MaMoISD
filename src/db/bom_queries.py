"""Общий рекурсивный обход для FIND_BOM и CALC_BOM (один снимок БД)."""

BOM_TREE_CTE = """
    WITH RECURSIVE selected_product AS (
        SELECT id FROM products WHERE id = :product_id
    ), selected_version AS (
        SELECT v.id FROM product_versions v
        JOIN selected_product p ON p.id = v.product_id
        WHERE CAST(:version_id AS integer) IS NULL OR v.id = :version_id
        ORDER BY (v.status = 'approved') DESC, v.version_number DESC
        LIMIT 1
    ), tree AS (
        SELECT b.*, 1 AS level, ARRAY[b.id] AS path,
               ARRAY[b.parent_version_id, b.component_version_id] AS version_path,
               ARRAY[b.position, b.id] AS sort_path,
               b.quantity / b.for_quantity * CAST(:production_quantity AS numeric) AS calculated_quantity
        FROM bom_items b JOIN selected_version v ON v.id = b.parent_version_id
        UNION ALL
        SELECT b.*, t.level + 1, t.path || b.id,
               t.version_path || b.component_version_id,
               t.sort_path || ARRAY[b.position, b.id],
               t.calculated_quantity * (b.quantity / b.for_quantity)
        FROM tree t JOIN bom_items b ON b.parent_version_id = t.component_version_id
    ), priced AS (
        SELECT t.*, p.id AS product_id, p.name AS product_name, p.category_id, p.product_kind,
               p.price, 'PRD-' || p.id::text AS designation,
               u.full_name AS unit_full_name, u.short_name AS unit_short_name,
               u.description AS unit_description,
               NOT EXISTS (SELECT 1 FROM bom_items b WHERE b.parent_version_id = t.component_version_id) AS is_leaf
        FROM tree t JOIN product_versions v ON v.id = t.component_version_id
        JOIN products p ON p.id = v.product_id
        JOIN measurement_units u ON u.id = t.unit_id
    )
"""
