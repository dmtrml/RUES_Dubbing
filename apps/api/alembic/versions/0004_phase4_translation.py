"""phase4_translation

Revision ID: 0004_phase4
Revises: 6dbc89117736
Create Date: 2026-06-20

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_phase4"
down_revision: str | None = "6dbc89117736"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "glossary_terms",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("source_term", sa.String(length=255), nullable=False),
        sa.Column("target_term", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "source_term", name="uq_glossary_project_source"),
    )
    op.create_index(
        op.f("ix_glossary_terms_project_id"),
        "glossary_terms",
        ["project_id"],
        unique=False,
    )

    op.add_column("segments", sa.Column("language_confidence", sa.Float(), nullable=True))
    op.add_column("segments", sa.Column("compact_translation", sa.Text(), nullable=True))
    op.add_column("segments", sa.Column("estimated_fit_ratio", sa.Float(), nullable=True))
    op.add_column(
        "segments",
        sa.Column("review_flags_json", sa.Text(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "segments", sa.Column("translation_provider", sa.String(length=80), nullable=True)
    )
    op.add_column(
        "segments", sa.Column("translation_model", sa.String(length=255), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("segments", "translation_model")
    op.drop_column("segments", "translation_provider")
    op.drop_column("segments", "review_flags_json")
    op.drop_column("segments", "estimated_fit_ratio")
    op.drop_column("segments", "compact_translation")
    op.drop_column("segments", "language_confidence")
    op.drop_index(op.f("ix_glossary_terms_project_id"), table_name="glossary_terms")
    op.drop_table("glossary_terms")
