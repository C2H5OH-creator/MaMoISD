"""Неизменяемые шаблоны и варианты с ограниченным интерпретатором правил."""
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from alembic import op

revision="0010"
down_revision="0009"
branch_labels=None
depends_on=None


def upgrade() -> None:
    op.create_table('configuration_templates',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('product_version_id',sa.Integer(),sa.ForeignKey('product_versions.id',ondelete='RESTRICT',name='fk_configuration_templates_version'),nullable=False),
        sa.Column('name',sa.String(255),nullable=False),
        sa.Column('parameters',JSONB(),nullable=False),
        sa.Column('rules',JSONB(),nullable=False,server_default=sa.func.jsonb_build_array()),
        sa.Column('created_at',sa.DateTime(),nullable=False,server_default=sa.func.now()),
        sa.CheckConstraint("btrim(name)<>''",name='ck_configuration_templates_name'),
        sa.CheckConstraint("jsonb_typeof(parameters)='array' AND jsonb_typeof(rules)='array'",name='ck_configuration_templates_arrays'),
    )
    op.execute('CREATE UNIQUE INDEX uq_configuration_templates_version_name ON configuration_templates(product_version_id,lower(btrim(name)))')
    op.create_table('configuration_variants',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('template_id',sa.Integer(),sa.ForeignKey('configuration_templates.id',ondelete='RESTRICT',name='fk_configuration_variants_template'),nullable=False),
        sa.Column('name',sa.String(255),nullable=False),
        sa.Column('configuration',JSONB(),nullable=False),
        sa.Column('snapshot',JSONB(),nullable=False),
        sa.Column('created_at',sa.DateTime(),nullable=False,server_default=sa.func.now()),
        sa.CheckConstraint("btrim(name)<>''",name='ck_configuration_variants_name'),
        sa.CheckConstraint("jsonb_typeof(configuration)='object' AND jsonb_typeof(snapshot)='object'",name='ck_configuration_variants_objects'),
    )
    op.execute('CREATE UNIQUE INDEX uq_configuration_variants_template_name ON configuration_variants(template_id,lower(btrim(name)))')
    script=Path(__file__).resolve().parents[1]/'sql'/'0010_configuration.sql'
    for statement in script.read_text(encoding='utf-8').split('-- statement\n'):
        if statement.strip():
            op.execute(sa.text(statement))


def downgrade() -> None:
    op.drop_table('configuration_variants')
    op.drop_table('configuration_templates')
    for signature in ['mispris_guard_configuration_immutable()','mispris_guard_configuration_variant()',
                      'mispris_build_configuration(integer,jsonb)','mispris_guard_configuration_template()',
                      'mispris_cfg_item_quantity(jsonb,jsonb,jsonb,integer,numeric)',
                      'mispris_cfg_item_enabled(jsonb,jsonb,jsonb,integer)',
                      'mispris_cfg_validate_values(jsonb,jsonb)','mispris_cfg_match(jsonb,jsonb,jsonb)',
                      'mispris_cfg_validate_parameters(jsonb)','mispris_cfg_number(text,boolean)',
                      'mispris_cfg_assert(boolean,text)']:
        op.execute(sa.text(f'DROP FUNCTION {signature}'))
