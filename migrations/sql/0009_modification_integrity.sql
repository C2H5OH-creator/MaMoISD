CREATE FUNCTION mispris_validate_modification_links() RETURNS void LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM product_versions v JOIN product_versions b ON b.id=v.base_version_id
        WHERE b.status<>'approved' OR b.product_id=v.product_id
    ) THEN
        RAISE EXCEPTION 'База модификации должна быть утверждённой версией другого изделия'
            USING ERRCODE='23514',CONSTRAINT='ck_mispris_modification_base';
    END IF;
    IF EXISTS (
        SELECT 1 FROM product_versions GROUP BY product_id
        HAVING count(DISTINCT base_version_id)>1 OR (count(base_version_id)>0 AND count(base_version_id)<count(*))
    ) THEN
        RAISE EXCEPTION 'Все версии модификации должны сохранять одну конкретную базовую версию'
            USING ERRCODE='23514',CONSTRAINT='ck_mispris_modification_lineage';
    END IF;
    IF EXISTS (SELECT 1 FROM bom_items b JOIN product_versions v ON v.id=b.parent_version_id
               WHERE b.is_base AND v.base_version_id IS NULL) THEN
        RAISE EXCEPTION 'Позиция с происхождением из базы требует базовую версию модификации'
            USING ERRCODE='23514',CONSTRAINT='ck_mispris_bom_origin';
    END IF;
    IF EXISTS (
        WITH RECURSIVE chain(version_id,base_id) AS (
            SELECT id,base_version_id FROM product_versions WHERE base_version_id IS NOT NULL
            UNION
            SELECT c.version_id,v.base_version_id FROM chain c JOIN product_versions v ON v.id=c.base_id
            WHERE v.base_version_id IS NOT NULL
        ) SELECT 1 FROM chain WHERE version_id=base_id
    ) THEN
        RAISE EXCEPTION 'Связи базовых версий не должны содержать цикл'
            USING ERRCODE='23514',CONSTRAINT='ck_mispris_modification_cycle';
    END IF;
END $$;
-- statement
CREATE FUNCTION mispris_guard_modification_version() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    IF NEW.base_version_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM product_versions WHERE id=NEW.base_version_id AND status='approved' AND product_id<>NEW.product_id
    ) THEN
        RAISE EXCEPTION 'База модификации должна быть утверждённой версией другого изделия'
            USING ERRCODE='23514',CONSTRAINT='ck_mispris_modification_base';
    END IF;
    IF EXISTS (SELECT 1 FROM product_versions WHERE product_id=NEW.product_id AND id<>NEW.id
               AND base_version_id IS DISTINCT FROM NEW.base_version_id) THEN
        RAISE EXCEPTION 'Нельзя менять базовую версию модификации между её версиями'
            USING ERRCODE='23514',CONSTRAINT='ck_mispris_modification_lineage';
    END IF;
    RETURN NEW;
END $$;
-- statement
CREATE FUNCTION mispris_guard_bom_origin() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
DECLARE parent product_versions%ROWTYPE;
BEGIN
    IF TG_OP='UPDATE' THEN
        IF NEW.is_base IS DISTINCT FROM OLD.is_base OR (OLD.is_base AND NEW.parent_version_id<>OLD.parent_version_id) THEN
            RAISE EXCEPTION 'Нельзя менять происхождение или переносить скопированную базовую позицию'
                USING ERRCODE='23514',CONSTRAINT='ck_mispris_bom_origin';
        END IF;
    ELSIF NEW.is_base THEN
        SELECT * INTO parent FROM product_versions WHERE id=NEW.parent_version_id;
        IF parent.base_version_id IS NULL OR NOT EXISTS (
            SELECT 1 FROM bom_items b WHERE
                (b.parent_version_id=parent.base_version_id OR (b.parent_version_id=parent.source_version_id AND b.is_base))
                AND ROW(b.component_version_id,b.quantity,b.for_quantity,b.unit_id,b.position)
                    = ROW(NEW.component_version_id,NEW.quantity,NEW.for_quantity,NEW.unit_id,NEW.position)
        ) THEN
            RAISE EXCEPTION 'Базовая позиция должна происходить из конкретной базовой или исходной версии'
                USING ERRCODE='23514',CONSTRAINT='ck_mispris_bom_origin';
        END IF;
    END IF;
    RETURN NEW;
END $$;
-- statement
CREATE TRIGGER mispris_modification_version_guard BEFORE INSERT ON product_versions
FOR EACH ROW EXECUTE FUNCTION mispris_guard_modification_version();
-- statement
CREATE TRIGGER mispris_bom_origin_guard BEFORE INSERT OR UPDATE ON bom_items
FOR EACH ROW EXECUTE FUNCTION mispris_guard_bom_origin();
