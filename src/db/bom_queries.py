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
    ), edges AS (
        SELECT b.id,b.parent_version_id,b.component_version_id,b.quantity,b.for_quantity,b.unit_id,b.position,b.is_base,
               u.full_name AS unit_full_name,u.short_name AS unit_short_name,u.description AS unit_description
        FROM bom_items b JOIN product_versions owner ON owner.id=b.parent_version_id
        JOIN measurement_units u ON u.id=b.unit_id WHERE owner.status='draft'
        UNION ALL
        SELECT s.* FROM product_versions owner CROSS JOIN LATERAL jsonb_to_recordset(owner.snapshot->'items') AS s(
            id integer,parent_version_id integer,component_version_id integer,quantity numeric,for_quantity numeric,
            unit_id integer,position integer,is_base boolean,unit_full_name text,unit_short_name text,unit_description text)
        WHERE owner.status='approved'
    ), tree AS (
        SELECT b.*, 1 AS level, ARRAY[b.id] AS path,
               ARRAY[b.parent_version_id, b.component_version_id] AS version_path,
               ARRAY[b.position, b.id] AS sort_path,
               b.quantity * CAST(:production_quantity AS numeric) AS numerator,
               b.for_quantity AS denominator
        FROM edges b JOIN selected_version v ON v.id = b.parent_version_id
        UNION ALL
        SELECT b.*, t.level + 1, t.path || b.id,
               t.version_path || b.component_version_id,
               t.sort_path || ARRAY[b.position, b.id],
               t.numerator * b.quantity, t.denominator * b.for_quantity
        FROM tree t JOIN edges b ON b.parent_version_id = t.component_version_id
    ), metadata AS (
        SELECT v.id AS version_id,p.id AS product_id,
            CASE WHEN v.status='approved' THEN v.snapshot->'product'->>'name' ELSE p.name END AS product_name,
            CASE WHEN v.status='approved' THEN (v.snapshot->'product'->>'category_id')::integer ELSE p.category_id END AS category_id,
            CASE WHEN v.status='approved' THEN v.snapshot->'product'->>'product_kind' ELSE p.product_kind END AS product_kind,
            CASE WHEN v.status='approved' THEN (v.snapshot->'product'->>'price')::numeric ELSE p.price END AS price,
            'PRD-'||p.id::text AS designation,
            CASE WHEN v.status='approved' THEN ARRAY(SELECT jsonb_array_elements_text(v.snapshot->'product'->'category_path'))::integer[]
                 ELSE ARRAY(WITH RECURSIVE ancestors(id,parent_id) AS (
                    SELECT id,parent_id FROM categories WHERE id=p.category_id
                    UNION ALL SELECT c.id,c.parent_id FROM categories c JOIN ancestors a ON c.id=a.parent_id
                 ) SELECT id FROM ancestors) END AS category_path
        FROM product_versions v JOIN products p ON p.id=v.product_id
    ), priced AS (
        SELECT t.*,t.numerator / t.denominator AS calculated_quantity,
               m.product_id,m.product_name,m.category_id,m.product_kind,m.price,m.designation,m.category_path,
               NOT EXISTS (SELECT 1 FROM edges b WHERE b.parent_version_id=t.component_version_id) AS is_leaf
        FROM tree t JOIN metadata m ON m.version_id=t.component_version_id
    )
"""

# Сохранённый вариант содержит уже выбранные пути и количества на одну единицу.
SNAPSHOT_BOM_CTE = """
    WITH RECURSIVE source AS (SELECT CAST(:snapshot AS jsonb) AS value),
    selected_product AS (SELECT (value->>'product_id')::integer AS id FROM source),
    selected_version AS (SELECT (value->>'version_id')::integer AS id FROM source),
    snapshot_items AS (
        SELECT s.id,s.parent_version_id,s.component_version_id,s.quantity,s.for_quantity,s.unit_id,s.position,s.is_base,
            s.unit_full_name,s.unit_short_name,s.unit_description,s.level,s.path,s.version_path,s.sort_path,
            s.product_id,s.product_name,s.category_id,s.product_kind,s.price,s.designation,s.category_path,s.is_leaf
        FROM source CROSS JOIN LATERAL jsonb_to_recordset(source.value->'items') AS s(
            id integer,parent_version_id integer,component_version_id integer,quantity numeric,for_quantity numeric,
            unit_id integer,position integer,is_base boolean,unit_full_name text,unit_short_name text,unit_description text,
            level integer,path integer[],version_path integer[],sort_path integer[],calculated_quantity numeric,
            product_id integer,product_name text,category_id integer,product_kind text,price numeric,designation text,
            category_path integer[],is_leaf boolean)
    ), tree AS (
        SELECT s.*, s.quantity * CAST(:production_quantity AS numeric) AS numerator,
               s.for_quantity AS denominator
        FROM snapshot_items s WHERE s.level = 1
        UNION ALL
        SELECT s.*, t.numerator * s.quantity, t.denominator * s.for_quantity
        FROM tree t JOIN snapshot_items s ON s.path[1:cardinality(t.path)] = t.path
             AND s.level = t.level + 1
    ), priced AS (
        SELECT t.*, t.numerator / t.denominator AS calculated_quantity FROM tree t
    )
"""
