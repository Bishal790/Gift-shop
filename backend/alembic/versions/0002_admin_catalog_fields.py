"""Add admin catalog fields without changing existing records."""
from alembic import op
import sqlalchemy as sa

revision = "0002_admin_catalog_fields"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("products", sa.Column("sku", sa.String(64), nullable=True))
    op.create_index("ix_products_sku", "products", ["sku"], unique=True)
    op.add_column("products", sa.Column("short_description", sa.String(400), nullable=False, server_default=""))
    op.add_column("products", sa.Column("is_featured", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("products", sa.Column("allow_gift_message", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("products", sa.Column("allow_customer_photo_upload", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("products", sa.Column("gift_wrapping_available", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("product_images", sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("occasions", sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("occasions", sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"))


def downgrade():
    op.drop_column("occasions", "sort_order")
    op.drop_column("occasions", "is_active")
    op.drop_column("product_images", "is_primary")
    op.drop_column("products", "gift_wrapping_available")
    op.drop_column("products", "allow_customer_photo_upload")
    op.drop_column("products", "allow_gift_message")
    op.drop_column("products", "is_featured")
    op.drop_column("products", "short_description")
    op.drop_index("ix_products_sku", table_name="products")
    op.drop_column("products", "sku")
