"""Record handled events so the consumer skips redeliveries."""

import sqlalchemy as sa
from alembic import op

revision = "003_processed_events"
down_revision = "002_user_outbox"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "processed_events",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "processed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )


def downgrade() -> None:
    op.drop_table("processed_events")
