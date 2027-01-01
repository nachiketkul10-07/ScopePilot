"""Store expiring email challenges separately from user accounts."""
import sqlalchemy as sa
from alembic import op

revision = "0007_email_challenges"
down_revision = "0006_audit_entity_index"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "email_challenges",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("ip_hash", sa.String(64), nullable=False, index=True),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("used", sa.Boolean(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("email_challenges")
