"""Phase 5 schema: change_analyses and change_items for scope change comparison.

Revision ID: 0005_phase5_changes
Revises: 0004_phase4_scope
Create Date: 2026-12-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_phase5_changes"
down_revision: str | None = "0004_phase4_scope"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_json_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "change_analyses",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("baseline_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("request_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("job_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("new_decision_ids_json", _json_type, nullable=False),
        sa.Column("reopened_decision_ids_json", _json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["baseline_id"],
            ["scope_baselines.id"],
            name=op.f("fk_change_analyses_baseline_id_scope_baselines"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["jobs.id"],
            name=op.f("fk_change_analyses_job_id_jobs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
            name=op.f("fk_change_analyses_owner_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_change_analyses_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["client_requests.id"],
            name=op.f("fk_change_analyses_request_id_client_requests"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_change_analyses")),
    )
    op.create_index(
        "ix_change_analyses_owner_project", "change_analyses", ["owner_id", "project_id"]
    )

    op.create_table(
        "change_items",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("change_analysis_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("change_type", sa.String(length=24), nullable=False),
        sa.Column("baseline_ref", sa.Text(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("quote_text", sa.Text(), nullable=True),
        sa.Column("start_offset", sa.Integer(), nullable=True),
        sa.Column("end_offset", sa.Integer(), nullable=True),
        sa.Column(
            "validation_status", sa.String(length=16), nullable=False, server_default="accepted"
        ),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("review_status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("reopened_decision_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "change_type IN ('added', 'changed', 'removed', 'contradicting', 'no_change')",
            name=op.f("ck_change_items_valid_change_type"),
        ),
        sa.CheckConstraint(
            "validation_status IN ('accepted', 'rejected')",
            name=op.f("ck_change_items_valid_change_validation_status"),
        ),
        sa.CheckConstraint(
            "review_status IN ('pending', 'accepted', 'dismissed')",
            name=op.f("ck_change_items_valid_change_review_status"),
        ),
        sa.ForeignKeyConstraint(
            ["change_analysis_id"],
            ["change_analyses.id"],
            name=op.f("fk_change_items_change_analysis_id_change_analyses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
            name=op.f("fk_change_items_owner_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reopened_decision_id"],
            ["decisions.id"],
            name=op.f("fk_change_items_reopened_decision_id_decisions"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_change_items")),
    )
    op.create_index("ix_change_items_analysis", "change_items", ["change_analysis_id"])


def downgrade() -> None:
    op.drop_index("ix_change_items_analysis", table_name="change_items")
    op.drop_table("change_items")
    op.drop_index("ix_change_analyses_owner_project", table_name="change_analyses")
    op.drop_table("change_analyses")
