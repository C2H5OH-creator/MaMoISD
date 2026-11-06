CREATE FUNCTION mispris_lock_catalog() RETURNS void LANGUAGE plpgsql VOLATILE
SET search_path = pg_catalog, public AS $$
BEGIN
    UPDATE catalog_write_guard SET revision = revision + 1 WHERE id = 1;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Отсутствует служебная строка сериализации каталога'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_mispris_guard';
    END IF;
END $$;
-- statement
CREATE FUNCTION mispris_lock_catalog_trigger() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    PERFORM mispris_lock_catalog();
    RETURN NULL;
END $$;
-- statement
CREATE FUNCTION mispris_enum_contains_value(p_enum integer, p_value integer)
RETURNS boolean LANGUAGE sql STABLE SET search_path = pg_catalog, public AS $$
    WITH RECURSIVE allowed(id) AS (
        SELECT p_enum
        UNION
        SELECT e.child_enum_id FROM enumeration_values e JOIN allowed a ON a.id=e.enum_id
        WHERE e.item_type='enum'
    )
    SELECT EXISTS (
        SELECT 1 FROM enumeration_values v JOIN allowed a ON a.id=v.enum_id
        WHERE v.id=p_value AND v.item_type='value'
    )
$$;
-- statement
CREATE FUNCTION mispris_validate_product(p_id integer) RETURNS void LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
DECLARE p products%ROWTYPE; invalid_id integer;
BEGIN
    SELECT * INTO p FROM products WHERE id=p_id;
    IF NOT FOUND THEN RETURN; END IF;
    SELECT v.parameter_id INTO invalid_id
    FROM product_parameter_values v
    JOIN parameters t ON t.id=v.parameter_id
    LEFT JOIN category_parameters c ON c.category_id=p.category_id AND c.parameter_id=v.parameter_id
    WHERE v.product_id=p_id AND (
        c.id IS NULL
        OR NOT CASE t.parameter_type
            WHEN 'integer' THEN v.val_int IS NOT NULL
            WHEN 'real' THEN v.val_real IS NOT NULL
            WHEN 'string' THEN v.val_str IS NOT NULL AND btrim(v.val_str)<>''
            WHEN 'datetime' THEN v.val_datetime IS NOT NULL
            WHEN 'enum' THEN v.enum_value_id IS NOT NULL AND mispris_enum_contains_value(t.enum_id,v.enum_value_id)
            ELSE false END
        OR (t.parameter_type IN ('integer','real') AND (
            (c.min_value IS NOT NULL AND coalesce(v.val_real,v.val_int::numeric)<c.min_value)
            OR (c.max_value IS NOT NULL AND coalesce(v.val_real,v.val_int::numeric)>c.max_value)
        ))
    ) LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Изделие id=%: параметр id=% не назначен категории, имеет неверный тип, перечисление или выходит за диапазон', p_id, invalid_id
            USING ERRCODE='23514', CONSTRAINT='ck_mispris_product_value';
    END IF;
    IF p.status='active' THEN
        SELECT c.parameter_id INTO invalid_id FROM category_parameters c
        WHERE c.category_id=p.category_id AND c.is_required AND NOT EXISTS (
            SELECT 1 FROM product_parameter_values v WHERE v.product_id=p_id AND v.parameter_id=c.parameter_id
        ) LIMIT 1;
        IF FOUND THEN
            RAISE EXCEPTION 'Изделие id=%: не заполнен обязательный параметр id=%. Сначала заполните значение или переведите изделие в черновик', p_id, invalid_id
                USING ERRCODE='23514', CONSTRAINT='ck_mispris_required_value';
        END IF;
    END IF;
END $$;
-- statement
CREATE FUNCTION mispris_guard_category() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    IF TG_OP<>'INSERT' AND OLD.parent_id IS NULL THEN
        IF TG_OP='DELETE' THEN
            RAISE EXCEPTION 'Нельзя удалить корневую вершину' USING ERRCODE='23514', CONSTRAINT='ck_mispris_root';
        END IF;
        IF ROW(NEW.id,NEW.name,NEW.code,NEW.parent_id) IS DISTINCT FROM ROW(OLD.id,OLD.name,OLD.code,OLD.parent_id) THEN
            RAISE EXCEPTION 'Нельзя изменить имя, обозначение или положение корня' USING ERRCODE='23514', CONSTRAINT='ck_mispris_root';
        END IF;
    END IF;
    IF TG_OP='DELETE' THEN RETURN OLD; END IF;
    IF NEW.parent_id IS NULL AND (NEW.name<>'Комплектующие ПК и серверов' OR NEW.code<>'ROOT') THEN
        RAISE EXCEPTION 'Корень должен иметь фиксированные имя и обозначение' USING ERRCODE='23514', CONSTRAINT='ck_mispris_root';
    END IF;
    IF NEW.parent_id IS NOT NULL AND EXISTS (
        WITH RECURSIVE ancestors(id,parent_id) AS (
            SELECT id,parent_id FROM categories WHERE id=NEW.parent_id
            UNION
            SELECT c.id,c.parent_id FROM categories c JOIN ancestors a ON c.id=a.parent_id
        ) SELECT 1 FROM ancestors WHERE id=NEW.id
    ) THEN
        RAISE EXCEPTION 'Перемещение категории создаёт цикл' USING ERRCODE='23514', CONSTRAINT='ck_mispris_category_cycle';
    END IF;
    IF TG_OP='UPDATE' AND NEW.quantity_unit_id IS DISTINCT FROM OLD.quantity_unit_id
        AND EXISTS (SELECT 1 FROM products WHERE category_id=OLD.id) THEN
        RAISE EXCEPTION 'Нельзя менять единицу количества категории с изделиями без явного преобразования данных'
            USING ERRCODE='23514', CONSTRAINT='ck_mispris_quantity_unit';
    END IF;
    RETURN NEW;
END $$;
-- statement
CREATE FUNCTION mispris_guard_metadata() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    IF TG_TABLE_NAME='parameters' THEN
        IF TG_OP='UPDATE' AND ROW(NEW.parameter_type,NEW.unit_id,NEW.enum_id) IS DISTINCT FROM ROW(OLD.parameter_type,OLD.unit_id,OLD.enum_id)
            AND EXISTS (SELECT 1 FROM product_parameter_values WHERE parameter_id=OLD.id) THEN
            RAISE EXCEPTION 'Нельзя менять тип, единицу или перечисление параметра с сохранёнными значениями'
                USING ERRCODE='23514', CONSTRAINT='ck_mispris_parameter_metadata';
        END IF;
        IF NEW.parameter_type NOT IN ('integer','real') AND EXISTS (
            SELECT 1 FROM category_parameters WHERE parameter_id=NEW.id AND (min_value IS NOT NULL OR max_value IS NOT NULL)
        ) THEN
            RAISE EXCEPTION 'Числовые ограничения несовместимы с типом параметра'
                USING ERRCODE='23514', CONSTRAINT='ck_mispris_parameter_bounds';
        END IF;
    ELSIF TG_TABLE_NAME='measurement_units' THEN
        IF ROW(NEW.full_name,NEW.short_name) IS DISTINCT FROM ROW(OLD.full_name,OLD.short_name) AND (
            EXISTS (SELECT 1 FROM parameters WHERE unit_id=OLD.id)
            OR EXISTS (SELECT 1 FROM specifications WHERE unit_id=OLD.id)
            OR EXISTS (SELECT 1 FROM categories WHERE quantity_unit_id=OLD.id)
        ) THEN
            RAISE EXCEPTION 'Нельзя переопределять используемую единицу измерения'
                USING ERRCODE='23514', CONSTRAINT='ck_mispris_unit_metadata';
        END IF;
    ELSIF TG_TABLE_NAME='category_parameters' THEN
        IF (NEW.min_value IS NOT NULL OR NEW.max_value IS NOT NULL) AND NOT EXISTS (
            SELECT 1 FROM parameters WHERE id=NEW.parameter_id AND parameter_type IN ('integer','real')
        ) THEN
            RAISE EXCEPTION 'Диапазон допускается только для числового параметра'
                USING ERRCODE='23514', CONSTRAINT='ck_mispris_parameter_bounds';
        END IF;
    ELSIF TG_TABLE_NAME='products' THEN
        IF NEW.category_id IS DISTINCT FROM OLD.category_id AND (
            SELECT quantity_unit_id FROM categories WHERE id=NEW.category_id
        ) IS DISTINCT FROM (SELECT quantity_unit_id FROM categories WHERE id=OLD.category_id) THEN
            RAISE EXCEPTION 'Нельзя переместить изделие между категориями с разными единицами количества без преобразования данных'
                USING ERRCODE='23514', CONSTRAINT='ck_mispris_quantity_unit';
        END IF;
    ELSIF TG_TABLE_NAME='enumeration_values' THEN
        IF TG_OP='UPDATE' AND OLD.item_type='value' AND (NEW.item_type<>'value' OR NEW.enum_id IS DISTINCT FROM OLD.enum_id) AND (
            EXISTS (SELECT 1 FROM product_parameter_values WHERE enum_value_id=OLD.id)
            OR EXISTS (SELECT 1 FROM specifications WHERE enum_value_id=OLD.id)
        ) THEN
            RAISE EXCEPTION 'Нельзя превращать используемое значение в ссылку или переносить его в другое перечисление'
                USING ERRCODE='23514', CONSTRAINT='ck_mispris_enum_value';
        END IF;
        IF NEW.item_type='enum' AND EXISTS (
            WITH RECURSIVE nested(id) AS (
                SELECT NEW.child_enum_id
                UNION
                SELECT e.child_enum_id FROM enumeration_values e JOIN nested n ON e.enum_id=n.id WHERE e.item_type='enum'
            ) SELECT 1 FROM nested WHERE id=NEW.enum_id
        ) THEN
            RAISE EXCEPTION 'Вложенное перечисление создаёт цикл'
                USING ERRCODE='23514', CONSTRAINT='ck_mispris_enum_cycle';
        END IF;
    ELSIF TG_TABLE_NAME='specifications' THEN
        IF NEW.enum_value_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM enumeration_values WHERE id=NEW.enum_value_id AND item_type='value'
        ) THEN
            RAISE EXCEPTION 'Спецификация должна ссылаться на конечное значение перечисления'
                USING ERRCODE='23514', CONSTRAINT='ck_mispris_specification_enum';
        END IF;
        IF EXISTS (
            SELECT 1 FROM specifications s WHERE s.id IS DISTINCT FROM NEW.id AND lower(btrim(s.name))=lower(btrim(NEW.name))
                AND s.value IS NOT DISTINCT FROM NEW.value AND s.enum_value_id IS NOT DISTINCT FROM NEW.enum_value_id
                AND s.unit_id IS NOT DISTINCT FROM NEW.unit_id AND s.custom_unit_full_name IS NOT DISTINCT FROM NEW.custom_unit_full_name
                AND s.custom_unit_short_name IS NOT DISTINCT FROM NEW.custom_unit_short_name
        ) THEN
            RAISE EXCEPTION 'Каноническая характеристика уже существует' USING ERRCODE='23505', CONSTRAINT='uq_specifications_canonical';
        END IF;
    END IF;
    RETURN NEW;
END $$;
-- statement
CREATE FUNCTION mispris_validate_changed_products() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
DECLARE item record;
BEGIN
    IF TG_TABLE_NAME='products' THEN
        IF TG_OP<>'INSERT' THEN PERFORM mispris_validate_product(OLD.id); END IF;
        IF TG_OP<>'DELETE' THEN PERFORM mispris_validate_product(NEW.id); END IF;
    ELSIF TG_TABLE_NAME='product_parameter_values' THEN
        IF TG_OP<>'INSERT' THEN PERFORM mispris_validate_product(OLD.product_id); END IF;
        IF TG_OP<>'DELETE' THEN PERFORM mispris_validate_product(NEW.product_id); END IF;
    ELSIF TG_TABLE_NAME='category_parameters' THEN
        FOR item IN SELECT id FROM products WHERE category_id IN (
            CASE WHEN TG_OP='INSERT' THEN NULL ELSE OLD.category_id END,
            CASE WHEN TG_OP='DELETE' THEN NULL ELSE NEW.category_id END
        ) LOOP PERFORM mispris_validate_product(item.id); END LOOP;
    ELSIF TG_TABLE_NAME='enumeration_values' THEN
        FOR item IN SELECT DISTINCT product_id AS id FROM product_parameter_values WHERE enum_value_id IS NOT NULL
        LOOP PERFORM mispris_validate_product(item.id); END LOOP;
    END IF;
    RETURN NULL;
END $$;
-- statement
CREATE FUNCTION mispris_validate_catalog() RETURNS void LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
DECLARE item record;
BEGIN
    IF (SELECT count(*) FROM categories WHERE parent_id IS NULL)<>1 OR NOT EXISTS (
        SELECT 1 FROM categories WHERE parent_id IS NULL AND name='Комплектующие ПК и серверов' AND code='ROOT'
    ) THEN RAISE EXCEPTION 'Некорректный корень категорий' USING ERRCODE='23514', CONSTRAINT='ck_mispris_root'; END IF;
    IF EXISTS (
        WITH RECURSIVE reachable(id) AS (
            SELECT id FROM categories WHERE parent_id IS NULL
            UNION SELECT c.id FROM categories c JOIN reachable r ON c.parent_id=r.id
        ) SELECT 1 FROM categories WHERE id NOT IN (SELECT id FROM reachable)
    ) THEN RAISE EXCEPTION 'Обнаружен цикл категорий' USING ERRCODE='23514', CONSTRAINT='ck_mispris_category_cycle'; END IF;
    IF EXISTS (
        WITH RECURSIVE paths(start_id,node_id) AS (
            SELECT enum_id,child_enum_id FROM enumeration_values WHERE item_type='enum'
            UNION SELECT p.start_id,e.child_enum_id FROM paths p JOIN enumeration_values e ON e.enum_id=p.node_id WHERE e.item_type='enum'
        ) SELECT 1 FROM paths WHERE start_id=node_id
    ) THEN RAISE EXCEPTION 'Обнаружен цикл перечислений' USING ERRCODE='23514', CONSTRAINT='ck_mispris_enum_cycle'; END IF;
    SELECT c.id INTO item FROM category_parameters c JOIN parameters p ON p.id=c.parameter_id
    WHERE p.parameter_type NOT IN ('integer','real') AND (c.min_value IS NOT NULL OR c.max_value IS NOT NULL) LIMIT 1;
    IF FOUND THEN RAISE EXCEPTION 'Назначение id=%: диапазон нечислового параметра', item.id USING ERRCODE='23514', CONSTRAINT='ck_mispris_parameter_bounds'; END IF;
    SELECT s.id INTO item FROM specifications s JOIN enumeration_values e ON e.id=s.enum_value_id WHERE e.item_type<>'value' LIMIT 1;
    IF FOUND THEN RAISE EXCEPTION 'Характеристика id=% ссылается на вложенное перечисление', item.id USING ERRCODE='23514', CONSTRAINT='ck_mispris_specification_enum'; END IF;
    FOR item IN SELECT id FROM products LOOP PERFORM mispris_validate_product(item.id); END LOOP;
END $$;
-- statement
SELECT mispris_validate_catalog();
-- statement
DO $$
DECLARE table_name text;
BEGIN
    FOREACH table_name IN ARRAY ARRAY['categories','products','measurement_units','parameters','enumerations','enumeration_values','category_parameters','product_parameter_values','specifications','product_specifications'] LOOP
        EXECUTE format('CREATE TRIGGER mispris_write_lock BEFORE INSERT OR UPDATE OR DELETE ON %I FOR EACH STATEMENT EXECUTE FUNCTION mispris_lock_catalog_trigger()',table_name);
    END LOOP;
    CREATE TRIGGER mispris_category_guard BEFORE INSERT OR UPDATE OR DELETE ON categories FOR EACH ROW EXECUTE FUNCTION mispris_guard_category();
    FOREACH table_name IN ARRAY ARRAY['parameters','category_parameters','enumeration_values','specifications'] LOOP
        EXECUTE format('CREATE TRIGGER mispris_metadata_guard BEFORE INSERT OR UPDATE ON %I FOR EACH ROW EXECUTE FUNCTION mispris_guard_metadata()',table_name);
    END LOOP;
    FOREACH table_name IN ARRAY ARRAY['products','measurement_units'] LOOP
        EXECUTE format('CREATE TRIGGER mispris_metadata_guard BEFORE UPDATE ON %I FOR EACH ROW EXECUTE FUNCTION mispris_guard_metadata()',table_name);
    END LOOP;
    FOREACH table_name IN ARRAY ARRAY['products','product_parameter_values','category_parameters','enumeration_values'] LOOP
        EXECUTE format('CREATE CONSTRAINT TRIGGER mispris_validate_products AFTER INSERT OR UPDATE OR DELETE ON %I DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION mispris_validate_changed_products()',table_name);
    END LOOP;
END $$;
