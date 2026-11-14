"""Справочники маршрутной технологии: подразделения, ГРЦ, профессии, ставки, классы операций."""
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "departments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.String(1000)),
        sa.CheckConstraint("btrim(code) <> ''", name="ck_departments_code_not_blank"),
        sa.CheckConstraint("btrim(name) <> ''", name="ck_departments_name_not_blank"),
    )
    op.execute("CREATE UNIQUE INDEX uq_departments_code_lower ON departments(lower(code))")

    op.create_table(
        "grcs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("department_id", sa.Integer(), sa.ForeignKey(
            "departments.id", ondelete="RESTRICT", name="fk_grcs_department_id",
        )),
        sa.Column("description", sa.String(1000)),
        sa.CheckConstraint("btrim(code) <> ''", name="ck_grcs_code_not_blank"),
        sa.CheckConstraint("btrim(name) <> ''", name="ck_grcs_name_not_blank"),
    )
    op.execute("CREATE UNIQUE INDEX uq_grcs_code_lower ON grcs(lower(code))")

    op.create_table(
        "professions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.String(1000)),
        sa.CheckConstraint("btrim(code) <> ''", name="ck_professions_code_not_blank"),
        sa.CheckConstraint("btrim(name) <> ''", name="ck_professions_name_not_blank"),
    )
    op.execute("CREATE UNIQUE INDEX uq_professions_code_lower ON professions(lower(code))")

    op.create_table(
        "profession_rates",
        sa.Column("profession_id", sa.Integer(), sa.ForeignKey(
            "professions.id", ondelete="CASCADE", name="fk_profession_rates_profession_id",
        ), primary_key=True),
        sa.Column("qualification_id", sa.Integer(), sa.ForeignKey(
            "enumeration_values.id", ondelete="RESTRICT", name="fk_profession_rates_qualification_id",
        ), primary_key=True),
        sa.Column("hourly_rate", sa.Numeric(12, 2), nullable=False),
        sa.CheckConstraint("hourly_rate >= 0", name="ck_profession_rates_rate_non_negative"),
    )

    op.create_table(
        "operation_classes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("parent_id", sa.Integer(), sa.ForeignKey(
            "operation_classes.id", ondelete="RESTRICT", name="fk_operation_classes_parent_id",
        )),
        sa.Column("description", sa.String(1000)),
        sa.CheckConstraint("btrim(code) <> ''", name="ck_operation_classes_code_not_blank"),
        sa.CheckConstraint("btrim(name) <> ''", name="ck_operation_classes_name_not_blank"),
    )
    op.execute("CREATE UNIQUE INDEX uq_operation_classes_code_lower ON operation_classes(lower(code))")

    script = Path(__file__).resolve().parents[1] / "sql" / "0013_technology_dictionaries.sql"
    for statement in script.read_text(encoding="utf-8").split("-- statement\n"):
        if statement.strip():
            op.execute(sa.text(statement))


def downgrade() -> None:
    op.drop_table("operation_classes")
    op.drop_table("profession_rates")
    op.drop_table("professions")
    op.drop_table("grcs")
    op.drop_table("departments")
    op.execute(sa.text("DROP FUNCTION mispris_guard_operation_class()"))
