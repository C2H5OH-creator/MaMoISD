"""Минимальные заказы на сохранённые варианты исполнения."""
from alembic import op
import sqlalchemy as sa

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "orders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="RESTRICT", name="fk_orders_product"), nullable=False),
        sa.Column("variant_id", sa.Integer(), sa.ForeignKey("configuration_variants.id", ondelete="RESTRICT", name="fk_orders_variant"), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("quantity > 0 AND quantity <> 'NaN'::numeric", name="ck_orders_quantity"),
    )
    op.create_index("ix_orders_product_id_id", "orders", ["product_id", "id"])
    op.execute(sa.text("""
        CREATE FUNCTION mispris_guard_order() RETURNS trigger LANGUAGE plpgsql
        SET search_path=pg_catalog,public AS $$
        DECLARE selected configuration_variants%ROWTYPE; owner_id integer;
        BEGIN
            IF TG_OP <> 'INSERT' THEN
                RAISE EXCEPTION 'Заказ неизменяем: создайте новый заказ'
                    USING ERRCODE='23514',CONSTRAINT='ck_mispris_order';
            END IF;
            SELECT * INTO selected FROM configuration_variants WHERE id=NEW.variant_id;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Вариант исполнения не найден'
                    USING ERRCODE='23514',CONSTRAINT='ck_mispris_order';
            END IF;
            SELECT v.product_id INTO owner_id FROM configuration_templates t
                JOIN product_versions v ON v.id=t.product_version_id WHERE t.id=selected.template_id;
            IF NEW.product_id IS DISTINCT FROM owner_id THEN
                RAISE EXCEPTION 'Вариант исполнения не принадлежит выбранному изделию'
                    USING ERRCODE='23514',CONSTRAINT='ck_mispris_order';
            END IF;
            -- Проверяем допустимость по неизменяемому шаблону, читаем затем сохранённый снимок.
            PERFORM mispris_build_configuration(selected.template_id,selected.configuration);
            IF EXISTS (
                SELECT 1 FROM jsonb_to_recordset(selected.snapshot->'items') AS item(
                    product_id integer,unit_id integer,is_leaf boolean)
                WHERE item.is_leaf GROUP BY item.product_id HAVING count(DISTINCT item.unit_id)>1
            ) THEN
                RAISE EXCEPTION 'Нельзя сформировать заказ: компонент использует разные единицы измерения'
                    USING ERRCODE='23514',CONSTRAINT='ck_mispris_order';
            END IF;
            RETURN NEW;
        END $$
    """))
    op.execute("""CREATE TRIGGER mispris_order_write_lock BEFORE INSERT OR UPDATE OR DELETE ON orders
        FOR EACH STATEMENT EXECUTE FUNCTION mispris_lock_catalog_trigger()""")
    op.execute("""CREATE TRIGGER mispris_order_guard BEFORE INSERT OR UPDATE OR DELETE ON orders
        FOR EACH ROW EXECUTE FUNCTION mispris_guard_order()""")


def downgrade() -> None:
    op.drop_table("orders")
    op.execute("DROP FUNCTION mispris_guard_order()")
