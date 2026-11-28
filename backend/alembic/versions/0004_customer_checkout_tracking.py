"""Add structured customer addresses and order tracking metadata."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0004_customer_checkout_tracking"
down_revision = "0003_occasion_image"
branch_labels = None
depends_on = None


def upgrade():
    for table in ("user_addresses", "order_addresses"):
        op.add_column(table, sa.Column("alternate_phone", sa.String(32), nullable=True))
        op.add_column(table, sa.Column("district", sa.String(100), nullable=True))
        op.add_column(table, sa.Column("locality", sa.String(120), nullable=True))
        op.add_column(table, sa.Column("house_number", sa.String(120), nullable=True))
        op.add_column(table, sa.Column("street_address", sa.String(240), nullable=True))
        op.add_column(table, sa.Column("landmark", sa.String(180), nullable=True))
    op.add_column("order_addresses", sa.Column("label", sa.String(40), nullable=False, server_default="Home"))
    op.add_column("orders", sa.Column("estimated_delivery_start", sa.DateTime(timezone=True), nullable=True))
    op.add_column("orders", sa.Column("estimated_delivery_end", sa.DateTime(timezone=True), nullable=True))
    op.add_column("order_items", sa.Column("preparation_days", sa.Integer(), nullable=True))
    op.add_column("order_status_history", sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key("fk_order_status_history_actor", "order_status_history", "users", ["actor_id"], ["id"], ondelete="SET NULL")
    op.create_table(
        "order_notification_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(48), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("order_id", "event_type", name="uq_order_notification_event"),
    )
    op.create_index("ix_order_notification_events_order_id", "order_notification_events", ["order_id"])


def downgrade():
    op.drop_index("ix_order_notification_events_order_id", table_name="order_notification_events")
    op.drop_table("order_notification_events")
    op.drop_constraint("fk_order_status_history_actor", "order_status_history", type_="foreignkey")
    op.drop_column("order_status_history", "actor_id")
    op.drop_column("orders", "estimated_delivery_end")
    op.drop_column("orders", "estimated_delivery_start")
    op.drop_column("order_items", "preparation_days")
    op.drop_column("order_addresses", "label")
    for table in ("order_addresses", "user_addresses"):
        for column in ("landmark", "street_address", "house_number", "locality", "district", "alternate_phone"):
            op.drop_column(table, column)
