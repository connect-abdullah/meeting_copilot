import enum
import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class MeetingStatus(str, enum.Enum):
    WAITING_FOR_MEETING = "WAITING_FOR_MEETING"
    TRANSCRIPT_PROCESSING = "TRANSCRIPT_PROCESSING"
    AI_PROCESSING = "AI_PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    TRANSCRIPT_UNAVAILABLE = "TRANSCRIPT_UNAVAILABLE"


class TranscriptState(str, enum.Enum):
    PENDING = "PENDING"
    INGESTING = "INGESTING"
    READY = "READY"
    FAILED = "FAILED"


class InsightStatus(str, enum.Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class SubscriptionStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    EXPIRED = "EXPIRED"
    FAILED = "FAILED"
    PENDING = "PENDING"


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False, index=True)
    name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    google_accounts: Mapped[list["GoogleAccount"]] = relationship(back_populates="user")
    meetings: Mapped[list["Meeting"]] = relationship(back_populates="user")


class GoogleAccount(Base, TimestampMixin):
    __tablename__ = "google_accounts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    google_sub: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    google_email: Mapped[Optional[str]] = mapped_column(String(320), nullable=True)
    people_resource_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    encrypted_access_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    encrypted_refresh_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    token_expiry: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    scopes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    user: Mapped[User] = relationship(back_populates="google_accounts")
    subscriptions: Mapped[list["WorkspaceSubscription"]] = relationship(back_populates="google_account")


class WorkspaceSubscription(Base, TimestampMixin):
    __tablename__ = "workspace_subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    google_account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("google_accounts.id"), nullable=False, index=True
    )
    subscription_name: Mapped[str] = mapped_column(String(512), unique=True, nullable=False)
    subscription_uid: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    target_resource: Mapped[str] = mapped_column(String(512), nullable=False)
    event_types: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    expire_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[SubscriptionStatus] = mapped_column(
        Enum(SubscriptionStatus, name="subscription_status"),
        default=SubscriptionStatus.PENDING,
        nullable=False,
    )

    google_account: Mapped[GoogleAccount] = relationship(back_populates="subscriptions")


class Meeting(Base, TimestampMixin):
    __tablename__ = "meetings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(64), default="google_meet", nullable=False)
    conference_record_name: Mapped[Optional[str]] = mapped_column(String(512), unique=True, nullable=True)
    space_name: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    title: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    start_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    end_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[MeetingStatus] = mapped_column(
        Enum(MeetingStatus, name="meeting_status"),
        default=MeetingStatus.WAITING_FOR_MEETING,
        nullable=False,
    )
    processing_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    user: Mapped[User] = relationship(back_populates="meetings")
    participants: Mapped[list["Participant"]] = relationship(back_populates="meeting", cascade="all, delete-orphan")
    transcripts: Mapped[list["Transcript"]] = relationship(back_populates="meeting", cascade="all, delete-orphan")
    insights: Mapped[Optional["MeetingInsight"]] = relationship(
        back_populates="meeting", uselist=False, cascade="all, delete-orphan"
    )


class Participant(Base, TimestampMixin):
    __tablename__ = "participants"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    meeting_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("meetings.id"), nullable=False, index=True)
    display_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    google_participant_name: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    google_user_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    meeting: Mapped[Meeting] = relationship(back_populates="participants")


class Transcript(Base, TimestampMixin):
    __tablename__ = "transcripts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    meeting_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("meetings.id"), nullable=False, index=True)
    google_transcript_name: Mapped[str] = mapped_column(String(512), unique=True, nullable=False)
    state: Mapped[TranscriptState] = mapped_column(
        Enum(TranscriptState, name="transcript_state"),
        default=TranscriptState.PENDING,
        nullable=False,
    )
    raw_metadata: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)

    meeting: Mapped[Meeting] = relationship(back_populates="transcripts")
    segments: Mapped[list["TranscriptSegment"]] = relationship(
        back_populates="transcript", cascade="all, delete-orphan", order_by="TranscriptSegment.segment_index"
    )


class TranscriptSegment(Base, TimestampMixin):
    __tablename__ = "transcript_segments"
    __table_args__ = (UniqueConstraint("transcript_id", "segment_index", name="uq_transcript_segment_index"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    transcript_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("transcripts.id"), nullable=False, index=True
    )
    speaker: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    start_offset: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    end_offset: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    segment_index: Mapped[int] = mapped_column(Integer, nullable=False)

    transcript: Mapped[Transcript] = relationship(back_populates="segments")


class MeetingInsight(Base, TimestampMixin):
    __tablename__ = "meeting_insights"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    meeting_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("meetings.id"), unique=True, nullable=False
    )
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    key_points: Mapped[Optional[list[Any]]] = mapped_column(JSONB, nullable=True)
    decisions: Mapped[Optional[list[Any]]] = mapped_column(JSONB, nullable=True)
    action_items: Mapped[Optional[list[Any]]] = mapped_column(JSONB, nullable=True)
    open_questions: Mapped[Optional[list[Any]]] = mapped_column(JSONB, nullable=True)
    status: Mapped[InsightStatus] = mapped_column(
        Enum(InsightStatus, name="insight_status"),
        default=InsightStatus.PENDING,
        nullable=False,
    )
    processing_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    meeting: Mapped[Meeting] = relationship(back_populates="insights")


class ProcessedEvent(Base, TimestampMixin):
    __tablename__ = "processed_events"
    __table_args__ = (
        UniqueConstraint("pubsub_message_id", name="uq_processed_pubsub_message"),
        UniqueConstraint("dedupe_key", name="uq_processed_dedupe_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pubsub_message_id: Mapped[str] = mapped_column(String(255), nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(512), nullable=False)
    event_type: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    payload: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
