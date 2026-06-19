"""Add phase 1 project and job fields.

Revision ID: 0002_phase1
Revises: 0001_initial
Create Date: 2026-06-19
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_phase1"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("source_filename", sa.String(length=255), nullable=True))
    op.add_column("projects", sa.Column("source_path", sa.Text(), nullable=True))
    op.add_column("projects", sa.Column("duration_ms", sa.Integer(), nullable=True))
    op.add_column("projects", sa.Column("file_size_bytes", sa.Integer(), nullable=True))
    op.add_column(
        "projects",
        sa.Column("expected_speakers_min", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "projects",
        sa.Column("expected_speakers_max", sa.Integer(), nullable=False, server_default="6"),
    )
    op.add_column(
        "projects",
        sa.Column("ducking_level", sa.Float(), nullable=False, server_default="0.18"),
    )

    op.add_column("jobs", sa.Column("attempt", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("jobs", sa.Column("payload_json", sa.Text(), nullable=False, server_default="{}"))
    op.add_column("jobs", sa.Column("result_json", sa.Text(), nullable=True))
    op.add_column("jobs", sa.Column("error_code", sa.String(length=80), nullable=True))
    op.add_column("jobs", sa.Column("error_message", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("jobs", "error_message")
    op.drop_column("jobs", "error_code")
    op.drop_column("jobs", "result_json")
    op.drop_column("jobs", "payload_json")
    op.drop_column("jobs", "attempt")
    op.drop_column("projects", "ducking_level")
    op.drop_column("projects", "expected_speakers_max")
    op.drop_column("projects", "expected_speakers_min")
    op.drop_column("projects", "file_size_bytes")
    op.drop_column("projects", "duration_ms")
    op.drop_column("projects", "source_path")
    op.drop_column("projects", "source_filename")

