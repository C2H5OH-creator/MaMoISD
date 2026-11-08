CREATE FUNCTION mispris_validate_bom() RETURNS void LANGUAGE plpgsql VOLATILE
SET search_path = pg_catalog, public AS $$
BEGIN
    IF EXISTS (
        WITH RECURSIVE reach(parent_id, component_id) AS (
            SELECT parent_version_id, component_version_id FROM bom_items
            UNION
            SELECT r.parent_id, b.component_version_id
            FROM reach r JOIN bom_items b ON b.parent_version_id = r.component_id
        )
        SELECT 1 FROM reach r
        JOIN product_versions p ON p.id = r.parent_id
        JOIN product_versions c ON c.id = r.component_id
        WHERE p.product_id = c.product_id
    ) THEN
        RAISE EXCEPTION 'Спецификация не может включать само изделие или содержать цикл'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_mispris_bom_cycle';
    END IF;
    IF EXISTS (
        SELECT 1 FROM bom_items b JOIN product_versions c ON c.id = b.component_version_id
        GROUP BY b.parent_version_id, c.product_id HAVING count(*) > 1
    ) THEN
        RAISE EXCEPTION 'Изделие-компонент уже включено в эту спецификацию'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_mispris_bom_duplicate_product';
    END IF;
END $$;
-- statement
CREATE FUNCTION mispris_validate_changed_bom() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    PERFORM mispris_validate_bom();
    RETURN NULL;
END $$;
-- statement
CREATE FUNCTION mispris_guard_bom_item() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    IF TG_OP <> 'INSERT' THEN
        IF EXISTS (SELECT 1 FROM product_versions WHERE id = OLD.parent_version_id AND status = 'approved') THEN
            RAISE EXCEPTION 'Нельзя изменять состав утверждённой версии'
                USING ERRCODE = '23514', CONSTRAINT = 'ck_mispris_bom_approved';
        END IF;
    END IF;
    IF TG_OP <> 'DELETE' THEN
        IF EXISTS (SELECT 1 FROM product_versions WHERE id = NEW.parent_version_id AND status = 'approved') THEN
            RAISE EXCEPTION 'Нельзя изменять состав утверждённой версии'
                USING ERRCODE = '23514', CONSTRAINT = 'ck_mispris_bom_approved';
        END IF;
        RETURN NEW;
    END IF;
    RETURN OLD;
END $$;
-- statement
CREATE FUNCTION mispris_guard_product_version() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    IF TG_OP <> 'INSERT' THEN
        IF OLD.status = 'approved' THEN
            RAISE EXCEPTION 'Нельзя изменять или удалять утверждённую версию'
                USING ERRCODE = '23514', CONSTRAINT = 'ck_mispris_version_approved';
        END IF;
    END IF;
    IF TG_OP = 'INSERT' AND NEW.status <> 'draft' THEN
        RAISE EXCEPTION 'Версия должна создаваться как черновик'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_mispris_version_draft';
    END IF;
    IF TG_OP = 'UPDATE' AND
       ROW(NEW.id, NEW.product_id, NEW.version_number, NEW.created_at, NEW.base_version_id)
       IS DISTINCT FROM ROW(OLD.id, OLD.product_id, OLD.version_number, OLD.created_at, OLD.base_version_id) THEN
        RAISE EXCEPTION 'Нельзя изменять идентификаторы и происхождение версии'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_mispris_version_identity';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END $$;
-- statement
DO $$ DECLARE table_name text; BEGIN
    FOREACH table_name IN ARRAY ARRAY['product_versions','bom_items','specification_changes'] LOOP
        EXECUTE format('CREATE TRIGGER mispris_bom_write_lock BEFORE INSERT OR UPDATE OR DELETE ON %I FOR EACH STATEMENT EXECUTE FUNCTION mispris_lock_catalog_trigger()', table_name);
    END LOOP;
    CREATE TRIGGER mispris_bom_item_guard BEFORE INSERT OR UPDATE OR DELETE ON bom_items
        FOR EACH ROW EXECUTE FUNCTION mispris_guard_bom_item();
    CREATE TRIGGER mispris_product_version_guard BEFORE INSERT OR UPDATE OR DELETE ON product_versions
        FOR EACH ROW EXECUTE FUNCTION mispris_guard_product_version();
    CREATE CONSTRAINT TRIGGER mispris_bom_validate AFTER INSERT OR UPDATE OR DELETE ON bom_items
        DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION mispris_validate_changed_bom();
END $$;
