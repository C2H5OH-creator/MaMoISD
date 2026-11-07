CREATE OR REPLACE FUNCTION mispris_guard_metadata() RETURNS trigger LANGUAGE plpgsql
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
    END IF;
    RETURN NEW;
END $$;
-- statement
CREATE OR REPLACE FUNCTION mispris_validate_catalog() RETURNS void LANGUAGE plpgsql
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
    FOR item IN SELECT id FROM products LOOP PERFORM mispris_validate_product(item.id); END LOOP;
END $$;
-- statement
SELECT mispris_validate_catalog();
