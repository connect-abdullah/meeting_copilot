"""initial schema

Revision ID: 001_initial
Revises:
Create Date: 2026-08-10
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("name", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "google_accounts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("google_sub", sa.String(255), nullable=False),
        sa.Column("google_email", sa.String(320), nullable=True),
        sa.Column("people_resource_id", sa.String(255), nullable=True),
        sa.Column("encrypted_access_token", sa.Text(), nullable=True),
        sa.Column("encrypted_refresh_token", sa.Text(), nullable=True),
        sa.Column("token_expiry", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scopes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_google_accounts_user_id", "google_accounts", ["user_id"])
    op.create_index("ix_google_accounts_google_sub", "google_accounts", ["google_sub"], unique=True)

    subscription_status = postgresql.ENUM(
        "ACTIVE", "EXPIRED", "FAILED", "PENDING", name="subscription_status", create_type=False
    )
    meeting_status = postgresql.ENUM(
        "WAITING_FOR_MEETING",
        "TRANSCRIPT_PROCESSING",
        "AI_PROCESSING",
        "COMPLETED",
        "FAILED",
        "TRANSCRIPT_UNAVAILABLE",
        name="meeting_status",
        create_type=False,
    )
    transcript_state = postgresql.ENUM(
        "PENDING", "INGESTING", "READY", "FAILED", name="transcript_state", create_type=False
    )
    insight_status = postgresql.ENUM(
        "PENDING", "PROCESSING", "COMPLETED", "FAILED", name="insight_status", create_type=False
    )

    op.execute(
        "CREATE TYPE subscription_status AS ENUM ('ACTIVE', 'EXPIRED', 'FAILED', 'PENDING')"
    )
    op.execute(
        "CREATE TYPE meeting_status AS ENUM ('WAITING_FOR_MEETING', 'TRANSCRIPT_PROCESSING', 'AI_PROCESSING', 'COMPLETED', 'FAILED', 'TRANSCRIPT_UNAVAILABLE')"
    )
    op.execute(
        "CREATE TYPE transcript_state AS ENUM ('PENDING', 'INGESTING', 'READY', 'FAILED')"
    )
    op.execute(
        "CREATE TYPE insight_status AS ENUM ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED')"
    )

    op.create_table(
        "workspace_subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("google_account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("google_accounts.id"), nullable=False),
        sa.Column("subscription_name", sa.String(512), nullable=False),
        sa.Column("subscription_uid", sa.String(255), nullable=True),
        sa.Column("target_resource", sa.String(512), nullable=False),
        sa.Column("event_types", postgresql.JSONB(), nullable=False),
        sa.Column("expire_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", subscription_status, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_workspace_subscriptions_google_account_id", "workspace_subscriptions", ["google_account_id"])
    op.create_index("ix_workspace_subscriptions_subscription_name", "workspace_subscriptions", ["subscription_name"], unique=True)

    op.create_table(
        "meetings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("provider", sa.String(64), nullable=False),
        sa.Column("conference_record_name", sa.String(512), nullable=True),
        sa.Column("space_name", sa.String(512), nullable=True),
        sa.Column("title", sa.String(512), nullable=True),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", meeting_status, nullable=False),
        sa.Column("processing_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_meetings_user_id", "meetings", ["user_id"])
    op.create_index("ix_meetings_conference_record_name", "meetings", ["conference_record_name"], unique=True)

    op.create_table(
        "participants",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("meeting_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("meetings.id"), nullable=False),
        sa.Column("display_name", sa.String(255), nullable=True),
        sa.Column("google_participant_name", sa.String(512), nullable=True),
        sa.Column("google_user_id", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_participants_meeting_id", "participants", ["meeting_id"])

    op.create_table(
        "transcripts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("meeting_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("meetings.id"), nullable=False),
        sa.Column("google_transcript_name", sa.String(512), nullable=False),
        sa.Column("state", transcript_state, nullable=False),
        sa.Column("raw_metadata", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_transcripts_meeting_id", "transcripts", ["meeting_id"])
    op.create_index("ix_transcripts_google_transcript_name", "transcripts", ["google_transcript_name"], unique=True)

    op.create_table(
        "transcript_segments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("transcript_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("transcripts.id"), nullable=False),
        sa.Column("speaker", sa.String(255), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("start_offset", sa.Float(), nullable=True),
        sa.Column("end_offset", sa.Float(), nullable=True),
        sa.Column("segment_index", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("transcript_id", "segment_index", name="uq_transcript_segment_index"),
    )
    op.create_index("ix_transcript_segments_transcript_id", "transcript_segments", ["transcript_id"])

    op.create_table(
        "meeting_insights",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("meeting_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("meetings.id"), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("key_points", postgresql.JSONB(), nullable=True),
        sa.Column("decisions", postgresql.JSONB(), nullable=True),
        sa.Column("action_items", postgresql.JSONB(), nullable=True),
        sa.Column("open_questions", postgresql.JSONB(), nullable=True),
        sa.Column("status", insight_status, nullable=False),
        sa.Column("processing_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_meeting_insights_meeting_id", "meeting_insights", ["meeting_id"], unique=True)

    op.create_table(
        "processed_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("pubsub_message_id", sa.String(255), nullable=False),
        sa.Column("dedupe_key", sa.String(512), nullable=False),
        sa.Column("event_type", sa.String(255), nullable=True),
        sa.Column("payload", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("pubsub_message_id", name="uq_processed_pubsub_message"),
        sa.UniqueConstraint("dedupe_key", name="uq_processed_dedupe_key"),
    )


def downgrade() -> None:
    op.drop_table("processed_events")
    op.drop_table("meeting_insights")
    op.drop_table("transcript_segments")
    op.drop_table("transcripts")
    op.drop_table("participants")
    op.drop_table("meetings")
    op.drop_table("workspace_subscriptions")
    op.drop_table("google_accounts")
    op.drop_table("users")
    sa.Enum(name="insight_status").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="transcript_state").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="meeting_status").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="subscription_status").drop(op.get_bind(), checkfirst=True)
