"""Несколько взаимно исключающих правил количества для одной позиции."""
from pathlib import Path

from alembic import op
import sqlalchemy as sa

revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None


def _original_function(name: str) -> str:
    # Замороженное определение ревизии 0010 нужно для точного восстановления при downgrade.
    script = (Path(__file__).resolve().parents[1] / 'sql' / '0010_configuration.sql').read_text(encoding='utf-8')
    prefix = f'CREATE FUNCTION {name}('
    statement = next(part.strip() for part in script.split('-- statement\n') if part.strip().startswith(prefix))
    return statement.replace('CREATE FUNCTION', 'CREATE OR REPLACE FUNCTION', 1)


def upgrade() -> None:
    guard = _original_function('mispris_guard_configuration_template')
    old = "rule->>'action' IN ('include','exclude','quantity') GROUP BY"
    new = "rule->>'action' IN ('include','exclude') GROUP BY"
    if old not in guard:
        raise RuntimeError('Не найдено исходное ограничение правил конфигурации')
    op.execute(sa.text(guard.replace(old, new)))
    op.execute(sa.text("""
        CREATE OR REPLACE FUNCTION mispris_cfg_item_quantity(rules jsonb,parameters jsonb,configuration jsonb,item_id integer,original numeric)
        RETURNS numeric LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
        DECLARE r jsonb; result numeric:=original; matched boolean:=false;
        BEGIN
            FOR r IN SELECT * FROM jsonb_array_elements(rules)
                     WHERE value->>'action'='quantity' AND (value->>'bom_item_id')::integer=item_id LOOP
                IF mispris_cfg_match(parameters,configuration,coalesce(r->'when','[]'::jsonb)) THEN
                    PERFORM mispris_cfg_assert(NOT matched,'Для позиции одновременно применяются несколько правил количества');
                    result:=(r->>'quantity')::numeric;
                    matched:=true;
                END IF;
            END LOOP;
            RETURN result;
        END $$
    """))


def downgrade() -> None:
    op.execute(sa.text("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM configuration_templates t,
                       LATERAL jsonb_array_elements(t.rules) rule
                       WHERE rule->>'action'='quantity'
                       GROUP BY t.id, rule->>'bom_item_id' HAVING count(*)>1) THEN
                RAISE EXCEPTION 'Откат невозможен: существуют шаблоны с несколькими правилами количества';
            END IF;
        END $$
    """))
    op.execute(sa.text(_original_function('mispris_guard_configuration_template')))
    op.execute(sa.text(_original_function('mispris_cfg_item_quantity')))
