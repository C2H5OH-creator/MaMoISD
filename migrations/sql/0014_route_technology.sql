CREATE FUNCTION mispris_guard_operation_input() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
DECLARE out_product integer; in_product integer; out_kind text;
BEGIN
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    SELECT product_id, kind INTO out_product, out_kind FROM route_operations WHERE id = NEW.out_operation_id;
    SELECT product_id INTO in_product FROM route_operations WHERE id = NEW.in_operation_id;
    IF out_product IS DISTINCT FROM in_product THEN
        RAISE EXCEPTION 'Входной ресурс должен принадлежать маршруту того же изделия'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_mispris_input_single_product';
    END IF;
    IF out_kind <> 'production' THEN
        RAISE EXCEPTION 'Потребляющая операция должна быть производственной'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_mispris_input_production_consumer';
    END IF;
    RETURN NEW;
END $$;
-- statement
CREATE FUNCTION mispris_validate_route() RETURNS void LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    IF EXISTS (
        WITH RECURSIVE paths(start_id, node_id) AS (
            SELECT out_operation_id, in_operation_id FROM operation_inputs
            UNION
            SELECT p.start_id, o.in_operation_id
            FROM paths p JOIN operation_inputs o ON o.out_operation_id = p.node_id
        ) SELECT 1 FROM paths WHERE start_id = node_id
    ) THEN
        RAISE EXCEPTION 'Маршрут не может содержать цикл во входных ресурсах'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_mispris_route_cycle';
    END IF;
END $$;
-- statement
CREATE FUNCTION mispris_validate_changed_route() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    PERFORM mispris_validate_route();
    RETURN NULL;
END $$;
-- statement
DO $$ DECLARE table_name text; BEGIN
    FOREACH table_name IN ARRAY ARRAY['route_operations','operation_inputs','operation_resources'] LOOP
        EXECUTE format('CREATE TRIGGER mispris_route_write_lock BEFORE INSERT OR UPDATE OR DELETE ON %I FOR EACH STATEMENT EXECUTE FUNCTION mispris_lock_catalog_trigger()', table_name);
    END LOOP;
    CREATE TRIGGER mispris_operation_input_guard BEFORE INSERT OR UPDATE OR DELETE ON operation_inputs
        FOR EACH ROW EXECUTE FUNCTION mispris_guard_operation_input();
    CREATE CONSTRAINT TRIGGER mispris_route_validate AFTER INSERT OR UPDATE OR DELETE ON operation_inputs
        DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION mispris_validate_changed_route();
END $$;
