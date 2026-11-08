CREATE FUNCTION mispris_cfg_assert(ok boolean,message text) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    IF NOT coalesce(ok,false) THEN
        RAISE EXCEPTION '%',message USING ERRCODE='23514',CONSTRAINT='ck_mispris_configuration';
    END IF;
END $$;
-- statement
CREATE FUNCTION mispris_cfg_number(value text,is_integer boolean) RETURNS numeric LANGUAGE plpgsql IMMUTABLE AS $$
BEGIN
    IF coalesce(value,'') !~ (CASE WHEN is_integer THEN '^-?[0-9]{1,12}$' ELSE '^-?[0-9]{1,12}(\.[0-9]{1,6})?$' END) THEN
        RAISE EXCEPTION 'Некорректное числовое значение конфигурации: до 12 цифр и 6 десятичных знаков'
            USING ERRCODE='23514',CONSTRAINT='ck_mispris_configuration';
    END IF;
    RETURN value::numeric;
END $$;
-- statement
CREATE FUNCTION mispris_cfg_validate_parameters(parameters jsonb) RETURNS void LANGUAGE plpgsql
SET search_path=pg_catalog,public AS $$
DECLARE p jsonb; v jsonb; n numeric; low numeric; high numeric;
BEGIN
    PERFORM mispris_cfg_assert(jsonb_typeof(parameters)='array','Параметры должны быть массивом');
    PERFORM mispris_cfg_assert(jsonb_array_length(parameters) BETWEEN 1 AND 32,'Нужно от 1 до 32 параметров');
    PERFORM mispris_cfg_assert((SELECT count(DISTINCT e->>'code')=count(*) FROM jsonb_array_elements(parameters) e),'Коды параметров должны быть уникальны');
    FOR p IN SELECT * FROM jsonb_array_elements(parameters) LOOP
        PERFORM mispris_cfg_assert(jsonb_typeof(p)='object' AND coalesce(p->>'code','')~'^[a-z][a-z0-9_]{0,63}$'
            AND length(btrim(coalesce(p->>'name',''))) BETWEEN 1 AND 255 AND p->>'type' IN ('enum','string','integer','real'),'Некорректное описание параметра');
        PERFORM mispris_cfg_assert(NOT EXISTS(SELECT 1 FROM jsonb_object_keys(p) AS keys(key) WHERE key<>ALL(ARRAY['code','name','type','values','minimum','maximum'])),'Неизвестное поле параметра');
        PERFORM mispris_cfg_assert(jsonb_typeof(coalesce(p->'values','[]'::jsonb))='array','Допустимые значения должны быть массивом');
        PERFORM mispris_cfg_assert(jsonb_array_length(coalesce(p->'values','[]'::jsonb))<=64,'Слишком много допустимых значений');
        PERFORM mispris_cfg_assert(p->>'type'<>'enum' OR jsonb_array_length(coalesce(p->'values','[]'::jsonb))>0,'Перечислению нужны значения');
        PERFORM mispris_cfg_assert((SELECT count(DISTINCT e)=count(*) FROM jsonb_array_elements(coalesce(p->'values','[]'::jsonb)) e),'Допустимые значения не должны повторяться');
        low:=NULL; high:=NULL;
        IF p->>'type' IN ('integer','real') THEN
            IF p->>'minimum' IS NOT NULL THEN low:=mispris_cfg_number(p->>'minimum',p->>'type'='integer'); END IF;
            IF p->>'maximum' IS NOT NULL THEN high:=mispris_cfg_number(p->>'maximum',p->>'type'='integer'); END IF;
            PERFORM mispris_cfg_assert(low IS NULL OR high IS NULL OR low<=high,'Минимум не должен превышать максимум');
        ELSE
            PERFORM mispris_cfg_assert(p->>'minimum' IS NULL AND p->>'maximum' IS NULL,'Диапазон допустим только для числового параметра');
        END IF;
        FOR v IN SELECT * FROM jsonb_array_elements(coalesce(p->'values','[]'::jsonb)) LOOP
            PERFORM mispris_cfg_assert(jsonb_typeof(v)='string' AND length(btrim(v#>>'{}')) BETWEEN 1 AND 255,'Допустимое значение должно быть непустой строкой');
            IF p->>'type' IN ('integer','real') THEN
                n:=mispris_cfg_number(v#>>'{}',p->>'type'='integer');
                PERFORM mispris_cfg_assert((low IS NULL OR n>=low) AND (high IS NULL OR n<=high),'Допустимое значение вне диапазона');
            END IF;
        END LOOP;
    END LOOP;
END $$;
-- statement
CREATE FUNCTION mispris_cfg_match(parameters jsonb,configuration jsonb,conditions jsonb) RETURNS boolean LANGUAGE plpgsql
SET search_path=pg_catalog,public AS $$
DECLARE c jsonb; p jsonb; candidate jsonb; candidates jsonb; matched boolean:=true; predicate boolean; actual text; expected text; op text;
BEGIN
    PERFORM mispris_cfg_assert(jsonb_typeof(conditions)='array','Условия должны быть массивом');
    PERFORM mispris_cfg_assert(jsonb_array_length(conditions)<=32,'Слишком много условий');
    FOR c IN SELECT * FROM jsonb_array_elements(conditions) LOOP
        PERFORM mispris_cfg_assert(jsonb_typeof(c)='object','Условие должно быть объектом');
        PERFORM mispris_cfg_assert(NOT EXISTS(SELECT 1 FROM jsonb_object_keys(c) AS keys(key) WHERE key<>ALL(ARRAY['parameter','operator','value'])),'Неизвестное поле условия');
        SELECT e INTO p FROM jsonb_array_elements(parameters) e WHERE e->>'code'=c->>'parameter';
        PERFORM mispris_cfg_assert(p IS NOT NULL,'Условие ссылается на неизвестный параметр');
        op:=c->>'operator';
        PERFORM mispris_cfg_assert(op IN ('eq','in','gte','lte'),'Неизвестный оператор условия');
        PERFORM mispris_cfg_assert(op NOT IN ('gte','lte') OR p->>'type' IN ('integer','real'),'Сравнение диапазона допустимо только для чисел');
        IF op='in' THEN
            PERFORM mispris_cfg_assert(jsonb_typeof(c->'value')='array','Оператор in требует массив');
            candidates:=c->'value';
            PERFORM mispris_cfg_assert(jsonb_array_length(candidates) BETWEEN 1 AND 64,'Нужен непустой список значений условия');
        ELSE
            PERFORM mispris_cfg_assert(jsonb_typeof(c->'value')='string','Оператор требует строковое значение');
            candidates:=jsonb_build_array(c->'value');
        END IF;
        predicate:=false;
        FOR candidate IN SELECT * FROM jsonb_array_elements(candidates) LOOP
            PERFORM mispris_cfg_assert(jsonb_typeof(candidate)='string' AND length(candidate#>>'{}') BETWEEN 1 AND 255,'Значение условия должно быть непустой строкой');
            expected:=candidate#>>'{}';
            IF p->>'type' IN ('integer','real') THEN
                PERFORM mispris_cfg_number(expected,p->>'type'='integer');
            END IF;
            IF configuration IS NOT NULL THEN
                actual:=configuration->>(p->>'code');
                IF p->>'type' IN ('integer','real') THEN
                    predicate:=predicate OR CASE op
                        WHEN 'gte' THEN actual::numeric>=expected::numeric
                        WHEN 'lte' THEN actual::numeric<=expected::numeric
                        ELSE actual::numeric=expected::numeric END;
                ELSE predicate:=predicate OR actual=expected;
                END IF;
            END IF;
        END LOOP;
        IF configuration IS NOT NULL THEN matched:=matched AND predicate; END IF;
    END LOOP;
    RETURN matched;
END $$;
-- statement
CREATE FUNCTION mispris_cfg_validate_values(parameters jsonb,configuration jsonb) RETURNS void LANGUAGE plpgsql
SET search_path=pg_catalog,public AS $$
DECLARE p jsonb; value text; n numeric;
BEGIN
    PERFORM mispris_cfg_assert(jsonb_typeof(configuration)='object','Конфигурация должна быть объектом');
    PERFORM mispris_cfg_assert(NOT EXISTS(SELECT 1 FROM jsonb_object_keys(configuration) AS keys(key) WHERE NOT EXISTS(SELECT 1 FROM jsonb_array_elements(parameters) param WHERE param->>'code'=key)),'Неизвестный параметр конфигурации');
    FOR p IN SELECT * FROM jsonb_array_elements(parameters) LOOP
        PERFORM mispris_cfg_assert(jsonb_typeof(configuration->(p->>'code'))='string','Нужны строковые значения всех параметров конфигурации');
        value:=configuration->>(p->>'code');
        PERFORM mispris_cfg_assert(length(value) BETWEEN 1 AND 255,'Значение конфигурации должно быть непустым');
        IF p->>'type' IN ('integer','real') THEN
            n:=mispris_cfg_number(value,p->>'type'='integer');
            PERFORM mispris_cfg_assert((p->>'minimum' IS NULL OR n>=(p->>'minimum')::numeric) AND (p->>'maximum' IS NULL OR n<=(p->>'maximum')::numeric),'Значение конфигурации вне диапазона');
            IF jsonb_array_length(coalesce(p->'values','[]'::jsonb))>0 THEN
                PERFORM mispris_cfg_assert(EXISTS(SELECT 1 FROM jsonb_array_elements_text(p->'values') v WHERE v::numeric=n),'Значение конфигурации отсутствует в допустимом списке');
            END IF;
        ELSIF jsonb_array_length(coalesce(p->'values','[]'::jsonb))>0 THEN
            PERFORM mispris_cfg_assert((p->'values') ? value,'Значение конфигурации отсутствует в допустимом списке');
        END IF;
    END LOOP;
END $$;
-- statement
CREATE FUNCTION mispris_cfg_item_enabled(rules jsonb,parameters jsonb,configuration jsonb,item_id integer) RETURNS boolean LANGUAGE plpgsql
SET search_path=pg_catalog,public AS $$
DECLARE r jsonb; included boolean:=true; excluded boolean:=false;
BEGIN
    FOR r IN SELECT * FROM jsonb_array_elements(rules) WHERE (value->>'bom_item_id')::integer=item_id LOOP
        IF r->>'action'='include' THEN included:=mispris_cfg_match(parameters,configuration,coalesce(r->'when','[]'::jsonb)); END IF;
        IF r->>'action'='exclude' THEN excluded:=mispris_cfg_match(parameters,configuration,coalesce(r->'when','[]'::jsonb)); END IF;
    END LOOP;
    RETURN included AND NOT excluded;
END $$;
-- statement
CREATE FUNCTION mispris_cfg_item_quantity(rules jsonb,parameters jsonb,configuration jsonb,item_id integer,original numeric) RETURNS numeric LANGUAGE plpgsql
SET search_path=pg_catalog,public AS $$
DECLARE r jsonb;
BEGIN
    FOR r IN SELECT * FROM jsonb_array_elements(rules) WHERE value->>'action'='quantity' AND (value->>'bom_item_id')::integer=item_id LOOP
        IF mispris_cfg_match(parameters,configuration,coalesce(r->'when','[]'::jsonb)) THEN RETURN (r->>'quantity')::numeric; END IF;
    END LOOP;
    RETURN original;
END $$;
-- statement
CREATE FUNCTION mispris_guard_configuration_template() RETURNS trigger LANGUAGE plpgsql
SET search_path=pg_catalog,public AS $$
DECLARE r jsonb; target integer; reachable integer[]; q numeric; action text;
BEGIN
    PERFORM mispris_cfg_assert(EXISTS(SELECT 1 FROM product_versions WHERE id=NEW.product_version_id AND status='approved'),'Шаблон требует утверждённую версию изделия');
    PERFORM mispris_cfg_validate_parameters(NEW.parameters);
    PERFORM mispris_cfg_assert(jsonb_typeof(NEW.rules)='array','Правила должны быть массивом');
    PERFORM mispris_cfg_assert(jsonb_array_length(NEW.rules)<=128,'Допускается до 128 правил');
    WITH RECURSIVE versions(id) AS (
        SELECT NEW.product_version_id
        UNION SELECT (e->>'component_version_id')::integer FROM versions v JOIN product_versions p ON p.id=v.id
              CROSS JOIN LATERAL jsonb_array_elements(p.snapshot->'items') e
    ) SELECT array_agg((e->>'id')::integer) INTO reachable FROM versions v JOIN product_versions p ON p.id=v.id
      CROSS JOIN LATERAL jsonb_array_elements(p.snapshot->'items') e;
    PERFORM mispris_cfg_assert(NOT EXISTS(SELECT 1 FROM jsonb_array_elements(NEW.rules) rule WHERE rule->>'action' IN ('include','exclude','quantity') GROUP BY rule->>'action',rule->>'bom_item_id' HAVING count(*)>1),'Действие для позиции не должно повторяться');
    FOR r IN SELECT * FROM jsonb_array_elements(NEW.rules) LOOP
        PERFORM mispris_cfg_assert(jsonb_typeof(r)='object','Правило должно быть объектом');
        action:=r->>'action';
        PERFORM mispris_cfg_assert(action IN ('include','exclude','quantity','forbid','require'),'Неизвестное действие правила');
        PERFORM mispris_cfg_match(NEW.parameters,NULL,coalesce(r->'when','[]'::jsonb));
        IF action IN ('include','exclude','quantity') THEN
            PERFORM mispris_cfg_assert(NOT EXISTS(SELECT 1 FROM jsonb_object_keys(r) AS keys(key) WHERE key<>ALL(CASE WHEN action='quantity' THEN ARRAY['action','bom_item_id','when','quantity'] ELSE ARRAY['action','bom_item_id','when'] END)),'Неизвестное поле правила позиции');
            PERFORM mispris_cfg_assert(jsonb_typeof(r->'bom_item_id')='number' AND coalesce(r->>'bom_item_id','')~'^[0-9]{1,10}$','Нужен целый ID позиции');
            PERFORM mispris_cfg_assert((r->>'bom_item_id')::numeric BETWEEN 1 AND 2147483647,'Некорректный ID позиции');
            target:=(r->>'bom_item_id')::integer;
            PERFORM mispris_cfg_assert(target=ANY(coalesce(reachable,ARRAY[]::integer[])),'Правило ссылается на позицию вне дерева шаблона');
            IF action='quantity' THEN
                q:=mispris_cfg_number(r->>'quantity',false);
                PERFORM mispris_cfg_assert(q>0,'Количество правила должно быть положительным');
            END IF;
        ELSE
            PERFORM mispris_cfg_assert(NOT EXISTS(SELECT 1 FROM jsonb_object_keys(r) AS keys(key) WHERE key<>ALL(CASE WHEN action='require' THEN ARRAY['action','when','requirements','message'] ELSE ARRAY['action','when','message'] END)),'Неизвестное поле ограничения');
            PERFORM mispris_cfg_assert(length(btrim(coalesce(r->>'message',''))) BETWEEN 1 AND 1000,'Ограничению нужно сообщение');
            IF action='require' THEN
                PERFORM mispris_cfg_assert(jsonb_typeof(r->'requirements')='array','Обязательная комбинация требует условий');
                PERFORM mispris_cfg_assert(jsonb_array_length(r->'requirements')>0,'Обязательная комбинация не должна быть пустой');
                PERFORM mispris_cfg_match(NEW.parameters,NULL,r->'requirements');
            END IF;
        END IF;
    END LOOP;
    RETURN NEW;
END $$;
-- statement
CREATE FUNCTION mispris_build_configuration(template_key integer,selected_values jsonb) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,public AS $$
DECLARE t configuration_templates%ROWTYPE; r jsonb; result jsonb; root_product integer;
BEGIN
    SELECT * INTO t FROM configuration_templates WHERE id=template_key;
    PERFORM mispris_cfg_assert(FOUND,'Шаблон конфигурации отсутствует');
    PERFORM mispris_cfg_validate_values(t.parameters,selected_values);
    FOR r IN SELECT * FROM jsonb_array_elements(t.rules) LOOP
        IF r->>'action'='forbid' AND mispris_cfg_match(t.parameters,selected_values,coalesce(r->'when','[]'::jsonb)) THEN
            PERFORM mispris_cfg_assert(false,'Запрещённая комбинация: '||(r->>'message'));
        END IF;
        IF r->>'action'='require' AND mispris_cfg_match(t.parameters,selected_values,coalesce(r->'when','[]'::jsonb))
           AND NOT mispris_cfg_match(t.parameters,selected_values,r->'requirements') THEN
            PERFORM mispris_cfg_assert(false,'Нарушена обязательная комбинация: '||(r->>'message'));
        END IF;
    END LOOP;
    SELECT product_id INTO root_product FROM product_versions WHERE id=t.product_version_id;
    WITH RECURSIVE edges AS (
        SELECT s.id,s.parent_version_id,s.component_version_id,
               mispris_cfg_item_quantity(t.rules,t.parameters,selected_values,s.id,s.quantity) AS quantity,
               s.for_quantity,s.unit_id,s.position,s.is_base,s.unit_full_name,s.unit_short_name,s.unit_description
        FROM product_versions owner CROSS JOIN LATERAL jsonb_to_recordset(owner.snapshot->'items') AS s(
            id integer,parent_version_id integer,component_version_id integer,quantity numeric,for_quantity numeric,
            unit_id integer,position integer,is_base boolean,unit_full_name text,unit_short_name text,unit_description text)
        WHERE owner.status='approved' AND mispris_cfg_item_enabled(t.rules,t.parameters,selected_values,s.id)
    ), tree AS (
        SELECT b.*,1 AS level,ARRAY[b.id] AS path,ARRAY[b.parent_version_id,b.component_version_id] AS version_path,
               ARRAY[b.position,b.id] AS sort_path,b.quantity/b.for_quantity AS calculated_quantity
        FROM edges b WHERE b.parent_version_id=t.product_version_id
        UNION ALL
        SELECT b.*,p.level+1,p.path||b.id,p.version_path||b.component_version_id,p.sort_path||ARRAY[b.position,b.id],
               p.calculated_quantity*(b.quantity/b.for_quantity)
        FROM tree p JOIN edges b ON b.parent_version_id=p.component_version_id
    ), priced AS (
        SELECT tree.*,v.product_id,v.snapshot->'product'->>'name' AS product_name,
            (v.snapshot->'product'->>'category_id')::integer AS category_id,
            v.snapshot->'product'->>'product_kind' AS product_kind,(v.snapshot->'product'->>'price')::numeric AS price,
            v.snapshot->'product'->>'designation' AS designation,
            ARRAY(SELECT jsonb_array_elements_text(v.snapshot->'product'->'category_path'))::integer[] AS category_path,
            jsonb_array_length(v.snapshot->'items')=0 AS is_leaf
        FROM tree JOIN product_versions v ON v.id=tree.component_version_id
    ) SELECT jsonb_build_object('product_id',root_product,'version_id',t.product_version_id,'items',
        coalesce(jsonb_agg(to_jsonb(p)||jsonb_build_object('quantity',p.quantity::text,'for_quantity',p.for_quantity::text,
            'calculated_quantity',p.calculated_quantity::text,'price',p.price::text) ORDER BY p.sort_path),'[]'::jsonb))
      INTO result FROM priced p;
    RETURN result;
END $$;
-- statement
CREATE FUNCTION mispris_guard_configuration_variant() RETURNS trigger LANGUAGE plpgsql
SET search_path=pg_catalog,public AS $$
BEGIN
    PERFORM mispris_cfg_assert(NEW.snapshot IS NULL,'Снимок варианта формируется сервером');
    NEW.snapshot:=mispris_build_configuration(NEW.template_id,NEW.configuration);
    RETURN NEW;
END $$;
-- statement
CREATE FUNCTION mispris_guard_configuration_immutable() RETURNS trigger LANGUAGE plpgsql
SET search_path=pg_catalog,public AS $$
BEGIN
    RAISE EXCEPTION 'Шаблоны и сохранённые варианты неизменяемы: создайте новый шаблон или вариант'
        USING ERRCODE='23514',CONSTRAINT='ck_mispris_configuration';
END $$;
-- statement
CREATE TRIGGER mispris_configuration_template_guard BEFORE INSERT ON configuration_templates
FOR EACH ROW EXECUTE FUNCTION mispris_guard_configuration_template();
-- statement
CREATE TRIGGER mispris_configuration_variant_guard BEFORE INSERT ON configuration_variants
FOR EACH ROW EXECUTE FUNCTION mispris_guard_configuration_variant();
-- statement
DO $$ DECLARE table_name text; BEGIN
    FOREACH table_name IN ARRAY ARRAY['configuration_templates','configuration_variants'] LOOP
        EXECUTE format('CREATE TRIGGER mispris_configuration_write_lock BEFORE INSERT OR UPDATE OR DELETE ON %I FOR EACH STATEMENT EXECUTE FUNCTION mispris_lock_catalog_trigger()',table_name);
        EXECUTE format('CREATE TRIGGER mispris_configuration_immutable BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION mispris_guard_configuration_immutable()',table_name);
    END LOOP;
END $$;
