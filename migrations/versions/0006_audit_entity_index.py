"""Add composite index for Expectation Match token lookup on audit_events.

Revision ID: 0006_audit_entity_index
Revises: 0005_phase5_changes
Create Date: 2027-01-01
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006_audit_entity_index"
down_revision: str | None = "0005_phase5_changes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_audit_events_entity_lookup",
        "audit_events",
        ["entity_type", "entity_id", "action"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_audit_events_entity_lookup", table_name="audit_events")
