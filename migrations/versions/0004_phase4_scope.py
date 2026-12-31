"""Phase 4 schema: work_items, dependency links, questions, brief_drafts, immutable baselines.

Revision ID: 0004_phase4_scope
Revises: 0003_phase3_cdd
Create Date: 2026-12-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_phase4_scope"
down_revision: str | None = "0003_phase3_cdd"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_json_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "work_items",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("source_finding_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("is_user_added", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
            name=op.f("fk_work_items_owner_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_work_items_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_finding_id"],
            ["findings.id"],
            name=op.f("fk_work_items_source_finding_id_findings"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_work_items")),
    )
    op.create_index("ix_work_items_owner_project", "work_items", ["owner_id", "project_id"])

    op.create_table(
        "decision_work_item_links",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("decision_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("work_item_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "link_basis", sa.String(length=24), nullable=False, server_default="ai_suggested"
        ),
        sa.Column(
            "review_status", sa.String(length=20), nullable=False, server_default="unverified"
        ),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "link_basis IN ('ai_suggested', 'domain_rule', 'user_added')",
            name=op.f("ck_decision_work_item_links_valid_link_basis"),
        ),
        sa.CheckConstraint(
            "review_status IN ('unverified', 'verified', 'rejected')",
            name=op.f("ck_decision_work_item_links_valid_link_review_status"),
        ),
        sa.ForeignKeyConstraint(
            ["decision_id"],
            ["decisions.id"],
            name=op.f("fk_decision_work_item_links_decision_id_decisions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
            name=op.f("fk_decision_work_item_links_owner_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_decision_work_item_links_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["work_item_id"],
            ["work_items.id"],
            name=op.f("fk_decision_work_item_links_work_item_id_work_items"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_decision_work_item_links")),
        sa.UniqueConstraint("decision_id", "work_item_id", name="uq_link_decision_work_item"),
    )
    op.create_index(
        "ix_links_owner_project", "decision_work_item_links", ["owner_id", "project_id"]
    )

    op.create_table(
        "questions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("decision_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("gap_finding_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("dedup_key", sa.String(length=64), nullable=False),
        sa.Column("prompt_text", sa.Text(), nullable=False),
        sa.Column("options_json", _json_type, nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("is_top_three", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("selected_answer", sa.Text(), nullable=True),
        sa.Column("answer_detail", sa.Text(), nullable=True),
        sa.Column("confirmed_by_human", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["decision_id"],
            ["decisions.id"],
            name=op.f("fk_questions_decision_id_decisions"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["gap_finding_id"],
            ["findings.id"],
            name=op.f("fk_questions_gap_finding_id_findings"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
            name=op.f("fk_questions_owner_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_questions_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_questions")),
    )
    op.create_index("ix_questions_owner_project", "questions", ["owner_id", "project_id"])

    op.create_table(
        "brief_drafts",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sections_json", _json_type, nullable=False),
        sa.Column("deliverables_json", _json_type, nullable=False),
        sa.Column("acceptance_criteria_json", _json_type, nullable=False),
        sa.Column("markdown_cache", sa.Text(), nullable=False, server_default=""),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
            name=op.f("fk_brief_drafts_owner_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_brief_drafts_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_brief_drafts")),
        sa.UniqueConstraint("project_id", name=op.f("uq_brief_drafts_project_id")),
    )

    op.create_table(
        "scope_baselines",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("baseline_number", sa.Integer(), nullable=False),
        sa.Column("source_draft_version", sa.Integer(), nullable=False),
        sa.Column("snapshot_json", _json_type, nullable=False),
        sa.Column("markdown", sa.Text(), nullable=False),
        sa.Column("change_summary", sa.Text(), nullable=True),
        sa.Column("approved_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["approved_by"],
            ["users.id"],
            name=op.f("fk_scope_baselines_approved_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
            name=op.f("fk_scope_baselines_owner_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_scope_baselines_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scope_baselines")),
        sa.UniqueConstraint("project_id", "baseline_number", name="uq_baseline_project_number"),
    )
    op.create_index("ix_baselines_owner_project", "scope_baselines", ["owner_id", "project_id"])

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            """
            CREATE OR REPLACE FUNCTION prevent_baseline_update()
            RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'scope_baselines rows are immutable';
            END;
            $$ LANGUAGE plpgsql;
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_scope_baselines_immutable
            BEFORE UPDATE ON scope_baselines
            FOR EACH ROW
            EXECUTE FUNCTION prevent_baseline_update();
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_scope_baselines_immutable ON scope_baselines;")
        op.execute("DROP FUNCTION IF EXISTS prevent_baseline_update();")

    op.drop_index("ix_baselines_owner_project", table_name="scope_baselines")
    op.drop_table("scope_baselines")
    op.drop_table("brief_drafts")
    op.drop_index("ix_questions_owner_project", table_name="questions")
    op.drop_table("questions")
    op.drop_index("ix_links_owner_project", table_name="decision_work_item_links")
    op.drop_table("decision_work_item_links")
    op.drop_index("ix_work_items_owner_project", table_name="work_items")
    op.drop_table("work_items")
