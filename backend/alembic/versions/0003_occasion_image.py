"""Allow an optional storefront image for occasions."""
from alembic import op
import sqlalchemy as sa

revision = "0003_occasion_image"
down_revision = "0002_admin_catalog_fields"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("occasions", sa.Column("image_url", sa.String(500), nullable=True))


def downgrade():
    op.drop_column("occasions", "image_url")
