"""Phase 3 schema: decisions and decision_triggers for Contextual Decision Discovery.

Revision ID: 0003_phase3_cdd
Revises: 0002_phase2_pipeline
Create Date: 2026-12-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_phase3_cdd"
down_revision: str | None = "0002_phase2_pipeline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_json_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "decisions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("request_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("job_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("decision_text", sa.Text(), nullable=False),
        sa.Column("original_text", sa.Text(), nullable=False),
        sa.Column("options_json", _json_type, nullable=False),
        sa.Column("why_it_matters", sa.Text(), nullable=False),
        sa.Column("affected_labels_json", _json_type, nullable=False),
        sa.Column("blocking", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("basis", sa.String(length=24), nullable=False, server_default="ai_suggested"),
        sa.Column("domain_rule_id", sa.String(length=64), nullable=True),
        sa.Column("priority", sa.String(length=24), nullable=False, server_default="decide_later"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="open"),
        sa.Column("selected_answer", sa.Text(), nullable=True),
        sa.Column("answer_note", sa.Text(), nullable=True),
        sa.Column("answer_source", sa.String(length=32), nullable=True),
        sa.Column(
            "validation_status", sa.String(length=20), nullable=False, server_default="accepted"
        ),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("review_status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column("dismiss_reason", sa.Text(), nullable=True),
        sa.Column("is_user_edited", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("dedup_key", sa.String(length=64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "basis IN ('ai_suggested', 'domain_rule', 'user_added')",
            name=op.f("ck_decisions_valid_decision_basis"),
        ),
        sa.CheckConstraint(
            "priority IN ('clarify_now', 'decide_later')",
            name=op.f("ck_decisions_valid_decision_priority"),
        ),
        sa.CheckConstraint(
            "status IN ('open', 'resolved', 'reopened')",
            name=op.f("ck_decisions_valid_decision_status"),
        ),
        sa.CheckConstraint(
            "validation_status IN ('accepted', 'critic_removed', 'rejected')",
            name=op.f("ck_decisions_valid_decision_validation_status"),
        ),
        sa.CheckConstraint(
            "review_status IN ('pending', 'accepted', 'edited', 'dismissed', 'not_applicable')",
            name=op.f("ck_decisions_valid_decision_review_status"),
        ),
        sa.ForeignKeyConstraint(
            ["job_id"], ["jobs.id"], name=op.f("fk_decisions_job_id_jobs"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
            name=op.f("fk_decisions_owner_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_decisions_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["client_requests.id"],
            name=op.f("fk_decisions_request_id_client_requests"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_decisions")),
        sa.UniqueConstraint("request_id", "dedup_key", name="uq_decisions_request_dedup"),
    )
    op.create_index("ix_decisions_owner_project", "decisions", ["owner_id", "project_id"])
    op.create_index(
        "ix_decisions_request_validation", "decisions", ["request_id", "validation_status"]
    )

    op.create_table(
        "decision_triggers",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("decision_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("request_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quote_text", sa.Text(), nullable=False),
        sa.Column("start_offset", sa.Integer(), nullable=False),
        sa.Column("end_offset", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "start_offset >= 0 AND end_offset > start_offset",
            name=op.f("ck_decision_triggers_valid_offsets"),
        ),
        sa.ForeignKeyConstraint(
            ["decision_id"],
            ["decisions.id"],
            name=op.f("fk_decision_triggers_decision_id_decisions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["client_requests.id"],
            name=op.f("fk_decision_triggers_request_id_client_requests"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_decision_triggers")),
    )
    op.create_index("ix_decision_triggers_decision", "decision_triggers", ["decision_id"])


def downgrade() -> None:
    op.drop_index("ix_decision_triggers_decision", table_name="decision_triggers")
    op.drop_table("decision_triggers")
    op.drop_index("ix_decisions_request_validation", table_name="decisions")
    op.drop_index("ix_decisions_owner_project", table_name="decisions")
    op.drop_table("decisions")
