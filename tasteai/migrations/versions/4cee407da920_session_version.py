"""Invalidate issued sessions after account changes."""
from alembic import op
import sqlalchemy as sa

revision = "4cee407da920"
down_revision = "8c1d9e2f4a70"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("session_version", sa.Integer(), nullable=False, server_default="0"))


def downgrade():
    op.drop_column("users", "session_version")
