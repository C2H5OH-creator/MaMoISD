CREATE FUNCTION mispris_capture_version(p_id integer) RETURNS jsonb LANGUAGE sql STABLE
SET search_path = pg_catalog, public AS $$
    SELECT jsonb_build_object(
        'product', jsonb_build_object('id',p.id,'name',p.name,'designation','PRD-'||p.id::text,
            'category_id',p.category_id,'product_kind',p.product_kind,'price',p.price::text,
            'category_path',(WITH RECURSIVE ancestors(id,parent_id) AS (
                SELECT id,parent_id FROM categories WHERE id=p.category_id
                UNION ALL SELECT c.id,c.parent_id FROM categories c JOIN ancestors a ON c.id=a.parent_id
            ) SELECT jsonb_agg(id ORDER BY id) FROM ancestors)),
        'items', coalesce((SELECT jsonb_agg(jsonb_build_object(
            'id',b.id,'parent_version_id',b.parent_version_id,'component_version_id',b.component_version_id,
            'quantity',b.quantity::text,'for_quantity',b.for_quantity::text,'unit_id',b.unit_id,
            'position',b.position,'is_base',b.is_base,'unit_full_name',u.full_name,
            'unit_short_name',u.short_name,'unit_description',u.description) ORDER BY b.position,b.id)
            FROM bom_items b JOIN measurement_units u ON u.id=b.unit_id WHERE b.parent_version_id=p_id), '[]'::jsonb))
    FROM product_versions v JOIN products p ON p.id=v.product_id WHERE v.id=p_id
$$;
-- statement
CREATE FUNCTION mispris_validate_version_units(p_id integer) RETURNS void LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    IF EXISTS (
        WITH RECURSIVE content(component_version_id,unit_id) AS (
            SELECT component_version_id,unit_id FROM bom_items WHERE parent_version_id=p_id
            UNION ALL
            SELECT b.component_version_id,b.unit_id FROM bom_items b JOIN content c ON b.parent_version_id=c.component_version_id
        ) SELECT 1 FROM content c JOIN product_versions v ON v.id=c.component_version_id
        WHERE NOT EXISTS (SELECT 1 FROM bom_items b WHERE b.parent_version_id=v.id)
        GROUP BY v.product_id HAVING count(DISTINCT c.unit_id)>1
    ) THEN
        RAISE EXCEPTION 'Нельзя утвердить состав: один компонент использует разные единицы измерения'
            USING ERRCODE='23514',CONSTRAINT='ck_mispris_approval_units';
    END IF;
END $$;
-- statement
CREATE OR REPLACE FUNCTION mispris_guard_product_version() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    IF TG_OP <> 'INSERT' THEN
        IF OLD.status='approved' THEN
            RAISE EXCEPTION 'Нельзя изменять или удалять утверждённую версию'
                USING ERRCODE='23514',CONSTRAINT='ck_mispris_version_approved';
        END IF;
    END IF;
    IF TG_OP='DELETE' THEN RETURN OLD; END IF;
    IF TG_OP='INSERT' THEN
        IF NEW.status<>'draft' OR NEW.snapshot IS NOT NULL THEN
            RAISE EXCEPTION 'Версия должна создаваться как черновик без снимка'
                USING ERRCODE='23514',CONSTRAINT='ck_mispris_version_draft';
        END IF;
        IF NEW.source_version_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM product_versions WHERE id=NEW.source_version_id AND product_id=NEW.product_id AND status='approved'
        ) THEN
            RAISE EXCEPTION 'Источник черновика должен быть утверждённой версией того же изделия'
                USING ERRCODE='23514',CONSTRAINT='ck_mispris_version_source';
        END IF;
    END IF;
    IF TG_OP='UPDATE' THEN
        IF ROW(NEW.id,NEW.product_id,NEW.version_number,NEW.created_at,NEW.base_version_id,NEW.source_version_id)
           IS DISTINCT FROM ROW(OLD.id,OLD.product_id,OLD.version_number,OLD.created_at,OLD.base_version_id,OLD.source_version_id) THEN
            RAISE EXCEPTION 'Нельзя изменять идентификаторы и происхождение версии'
                USING ERRCODE='23514',CONSTRAINT='ck_mispris_version_identity';
        END IF;
        IF NEW.snapshot IS DISTINCT FROM OLD.snapshot THEN
            RAISE EXCEPTION 'Снимок формируется только при утверждении версии'
                USING ERRCODE='23514',CONSTRAINT='ck_mispris_version_snapshot';
        END IF;
        IF NEW.status='approved' THEN
            IF EXISTS (SELECT 1 FROM bom_items b JOIN product_versions c ON c.id=b.component_version_id
                       WHERE b.parent_version_id=NEW.id AND c.status<>'approved') THEN
                RAISE EXCEPTION 'Сначала утвердите все версии компонентов'
                    USING ERRCODE='23514',CONSTRAINT='ck_mispris_approval_components';
            END IF;
            PERFORM mispris_validate_bom();
            PERFORM mispris_validate_version_units(NEW.id);
            NEW.snapshot := mispris_capture_version(NEW.id);
            NEW.approved_at := coalesce(NEW.approved_at,clock_timestamp());
        END IF;
    END IF;
    RETURN NEW;
END $$;
-- statement
CREATE FUNCTION mispris_guard_change_history() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    RAISE EXCEPTION 'Историю изменений нельзя переписывать или удалять'
        USING ERRCODE='23514',CONSTRAINT='ck_mispris_change_history_immutable';
END $$;
-- statement
CREATE TRIGGER mispris_change_history_guard BEFORE UPDATE OR DELETE ON specification_changes
FOR EACH ROW EXECUTE FUNCTION mispris_guard_change_history();
