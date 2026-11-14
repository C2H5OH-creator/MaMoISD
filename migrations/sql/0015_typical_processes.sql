CREATE FUNCTION mispris_guard_typical_process() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN RETURN NEW; END IF;
    IF TG_OP = 'DELETE' AND NOT EXISTS (
        SELECT 1 FROM products WHERE typical_process_id = OLD.id
    ) THEN
        RETURN OLD;
    END IF;
    IF EXISTS (SELECT 1 FROM products WHERE typical_process_id = OLD.id) THEN
        RAISE EXCEPTION 'Типовой техпроцесс используется изделиями и неизменяем'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_mispris_typical_process_immutable';
    END IF;
    RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END $$;
-- statement
CREATE FUNCTION mispris_guard_typical_process_child() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
DECLARE process_id integer; candidate record;
BEGIN
    candidate := CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
    IF TG_TABLE_NAME = 'typical_process_resources' THEN
        SELECT typical_process_id INTO process_id FROM typical_process_operations WHERE id = candidate.tp_operation_id;
    ELSE
        process_id := candidate.typical_process_id;
    END IF;
    IF process_id IS NOT NULL AND EXISTS (SELECT 1 FROM products WHERE typical_process_id = process_id) THEN
        RAISE EXCEPTION 'Типовой техпроцесс используется изделиями и неизменяем'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_mispris_typical_process_immutable';
    END IF;
    RETURN candidate;
END $$;
-- statement
CREATE FUNCTION mispris_guard_route_vs_typical_process() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    IF EXISTS (SELECT 1 FROM products WHERE id = NEW.product_id AND typical_process_id IS NOT NULL) THEN
        RAISE EXCEPTION 'У изделия с типовым техпроцессом не может быть собственного маршрута'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_mispris_route_vs_typical_process';
    END IF;
    RETURN NEW;
END $$;
-- statement
CREATE FUNCTION mispris_guard_product_typical_process() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    IF NEW.typical_process_id IS NOT NULL
        AND NEW.typical_process_id IS DISTINCT FROM OLD.typical_process_id
        AND EXISTS (SELECT 1 FROM route_operations WHERE product_id = NEW.id) THEN
        RAISE EXCEPTION 'У изделия с собственным маршрутом не может быть типового техпроцесса'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_mispris_route_vs_typical_process';
    END IF;
    RETURN NEW;
END $$;
-- statement
DO $$ DECLARE table_name text; BEGIN
    FOREACH table_name IN ARRAY ARRAY['typical_processes','typical_process_operations','typical_process_resources'] LOOP
        EXECUTE format('CREATE TRIGGER mispris_typical_write_lock BEFORE INSERT OR UPDATE OR DELETE ON %I FOR EACH STATEMENT EXECUTE FUNCTION mispris_lock_catalog_trigger()', table_name);
    END LOOP;
    CREATE TRIGGER mispris_typical_process_guard BEFORE UPDATE OR DELETE ON typical_processes
        FOR EACH ROW EXECUTE FUNCTION mispris_guard_typical_process();
    CREATE TRIGGER mispris_tp_operation_guard BEFORE INSERT OR UPDATE OR DELETE ON typical_process_operations
        FOR EACH ROW EXECUTE FUNCTION mispris_guard_typical_process_child();
    CREATE TRIGGER mispris_tp_resource_guard BEFORE INSERT OR UPDATE OR DELETE ON typical_process_resources
        FOR EACH ROW EXECUTE FUNCTION mispris_guard_typical_process_child();
    CREATE TRIGGER mispris_route_vs_typical_guard BEFORE INSERT OR UPDATE ON route_operations
        FOR EACH ROW EXECUTE FUNCTION mispris_guard_route_vs_typical_process();
    CREATE TRIGGER mispris_product_typical_process_guard BEFORE UPDATE OF typical_process_id ON products
        FOR EACH ROW EXECUTE FUNCTION mispris_guard_product_typical_process();
END $$;
