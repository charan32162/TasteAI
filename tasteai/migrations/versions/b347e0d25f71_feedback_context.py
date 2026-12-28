"""Keep feedback replay data separate from explicit taste settings."""
from alembic import op
import sqlalchemy as sa

revision = "b347e0d25f71"
down_revision = "4cee407da920"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("taste_profiles", sa.Column("learning_enabled", sa.Boolean(),
                                             nullable=False, server_default=sa.true()))
    op.add_column("taste_profiles", sa.Column("learning_base", sa.JSON(), nullable=True))
    op.add_column("food_events", sa.Column("learning_context", sa.JSON(), nullable=True))
    op.add_column("food_events", sa.Column("request_key", sa.String(80), nullable=True))
    op.create_index("uq_feedback_request", "food_events", ["user_id", "request_key"], unique=True)


def downgrade():
    op.drop_index("uq_feedback_request", table_name="food_events")
    op.drop_column("food_events", "request_key")
    op.drop_column("food_events", "learning_context")
    op.drop_column("taste_profiles", "learning_base")
    op.drop_column("taste_profiles", "learning_enabled")
