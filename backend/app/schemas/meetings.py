from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class UserRead(BaseModel):
    id: UUID
    email: str
    name: Optional[str] = None
    google_connected: bool = False
    subscription_status: Optional[str] = None

    class Config:
        from_attributes = True


class ActionItem(BaseModel):
    task: str
    owner: Optional[str] = None
    deadline: Optional[str] = None


class MeetingInsightsPayload(BaseModel):
    summary: str = ""
    key_points: list[str] = Field(default_factory=list)
    decisions: list[str] = Field(default_factory=list)
    action_items: list[ActionItem] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)


class MeetingListItem(BaseModel):
    id: UUID
    title: Optional[str] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    status: str
    provider: str = "google_meet"
    processing_error: Optional[str] = None

    class Config:
        from_attributes = True


class ParticipantRead(BaseModel):
    id: UUID
    display_name: Optional[str] = None

    class Config:
        from_attributes = True


class MeetingDetail(MeetingListItem):
    conference_record_name: Optional[str] = None
    participants: list[ParticipantRead] = Field(default_factory=list)


class TranscriptSegmentRead(BaseModel):
    speaker: Optional[str] = None
    text: str
    start: Optional[float] = None
    end: Optional[float] = None
    index: int


class TranscriptRead(BaseModel):
    meeting_id: UUID
    provider: str = "google_meet"
    state: str
    segments: list[TranscriptSegmentRead] = Field(default_factory=list)


class InsightsRead(BaseModel):
    meeting_id: UUID
    status: str
    summary: Optional[str] = None
    key_points: list[Any] = Field(default_factory=list)
    decisions: list[Any] = Field(default_factory=list)
    action_items: list[Any] = Field(default_factory=list)
    open_questions: list[Any] = Field(default_factory=list)
    processing_error: Optional[str] = None


class NormalizedParticipant(BaseModel):
    name: str


class NormalizedSegment(BaseModel):
    speaker: Optional[str] = None
    text: str
    start: Optional[float] = None
    end: Optional[float] = None


class NormalizedTranscript(BaseModel):
    meeting_id: str
    provider: str = "google_meet"
    participants: list[NormalizedParticipant] = Field(default_factory=list)
    segments: list[NormalizedSegment] = Field(default_factory=list)
