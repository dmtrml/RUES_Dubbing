"""phase5_tts

Revision ID: 0005_phase5
Revises: 0004_phase4
Create Date: 2026-06-23

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_phase5"
down_revision: str | None = "0004_phase4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "voice_profiles",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("external_voice_id", sa.String(length=255), nullable=True),
        sa.Column("reference_audio_path", sa.Text(), nullable=True),
        sa.Column("reference_text", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("settings_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_voice_profiles_provider"),
        "voice_profiles",
        ["provider"],
        unique=False,
    )

    op.create_table(
        "tts_assets",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("segment_id", sa.String(length=36), nullable=False),
        sa.Column("voice_profile_id", sa.String(length=36), nullable=False),
        sa.Column("generation_number", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("external_request_id", sa.String(length=255), nullable=True),
        sa.Column("model_id", sa.String(length=255), nullable=False),
        sa.Column("cache_key", sa.String(length=64), nullable=False),
        sa.Column("text_hash", sa.String(length=64), nullable=False),
        sa.Column("settings_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("source_path", sa.Text(), nullable=True),
        sa.Column("wav_path", sa.Text(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("fit_ratio", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="READY"),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("cache_source_asset_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["cache_source_asset_id"], ["tts_assets.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["segment_id"], ["segments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["voice_profile_id"], ["voice_profiles.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "segment_id", "generation_number", name="uq_tts_asset_generation"
        ),
    )
    op.create_index(op.f("ix_tts_assets_cache_key"), "tts_assets", ["cache_key"], unique=False)
    op.create_index(op.f("ix_tts_assets_segment_id"), "tts_assets", ["segment_id"], unique=False)
    op.create_index(op.f("ix_tts_assets_status"), "tts_assets", ["status"], unique=False)
    op.create_index(
        op.f("ix_tts_assets_voice_profile_id"),
        "tts_assets",
        ["voice_profile_id"],
        unique=False,
    )

    with op.batch_alter_table("speakers") as batch_op:
        batch_op.add_column(sa.Column("voice_profile_id", sa.String(length=36), nullable=True))
        batch_op.create_foreign_key(
            "fk_speakers_voice_profile_id_voice_profiles",
            "voice_profiles",
            ["voice_profile_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            op.f("ix_speakers_voice_profile_id"), ["voice_profile_id"], unique=False
        )

    with op.batch_alter_table("segments") as batch_op:
        batch_op.create_foreign_key(
            "fk_segments_voice_profile_id_voice_profiles",
            "voice_profiles",
            ["voice_profile_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_foreign_key(
            "fk_segments_active_tts_asset_id_tts_assets",
            "tts_assets",
            ["active_tts_asset_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            op.f("ix_segments_voice_profile_id"), ["voice_profile_id"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("segments") as batch_op:
        batch_op.drop_index(op.f("ix_segments_voice_profile_id"))
        batch_op.drop_constraint(
            "fk_segments_active_tts_asset_id_tts_assets", type_="foreignkey"
        )
        batch_op.drop_constraint(
            "fk_segments_voice_profile_id_voice_profiles", type_="foreignkey"
        )

    with op.batch_alter_table("speakers") as batch_op:
        batch_op.drop_index(op.f("ix_speakers_voice_profile_id"))
        batch_op.drop_constraint(
            "fk_speakers_voice_profile_id_voice_profiles", type_="foreignkey"
        )
        batch_op.drop_column("voice_profile_id")

    op.drop_index(op.f("ix_tts_assets_voice_profile_id"), table_name="tts_assets")
    op.drop_index(op.f("ix_tts_assets_status"), table_name="tts_assets")
    op.drop_index(op.f("ix_tts_assets_segment_id"), table_name="tts_assets")
    op.drop_index(op.f("ix_tts_assets_cache_key"), table_name="tts_assets")
    op.drop_table("tts_assets")
    op.drop_index(op.f("ix_voice_profiles_provider"), table_name="voice_profiles")
    op.drop_table("voice_profiles")
