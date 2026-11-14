CREATE FUNCTION mispris_guard_operation_class() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    IF NEW.parent_id IS NOT NULL AND EXISTS (
        WITH RECURSIVE ancestors(id, parent_id) AS (
            SELECT id, parent_id FROM operation_classes WHERE id = NEW.parent_id
            UNION
            SELECT c.id, c.parent_id FROM operation_classes c JOIN ancestors a ON c.id = a.parent_id
        ) SELECT 1 FROM ancestors WHERE id = NEW.id
    ) THEN
        RAISE EXCEPTION 'Перемещение класса операции создаёт цикл'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_mispris_operation_class_cycle';
    END IF;
    RETURN NEW;
END $$;
-- statement
DO $$ DECLARE table_name text; BEGIN
    FOREACH table_name IN ARRAY ARRAY['departments','grcs','professions','profession_rates','operation_classes'] LOOP
        EXECUTE format('CREATE TRIGGER mispris_technology_write_lock BEFORE INSERT OR UPDATE OR DELETE ON %I FOR EACH STATEMENT EXECUTE FUNCTION mispris_lock_catalog_trigger()', table_name);
    END LOOP;
    CREATE TRIGGER mispris_operation_class_guard BEFORE INSERT OR UPDATE OR DELETE ON operation_classes
        FOR EACH ROW EXECUTE FUNCTION mispris_guard_operation_class();
END $$;
