from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.logging import get_logger
from app.integrations.google import meet as meet_api
from app.models import (
    GoogleAccount,
    InsightStatus,
    Meeting,
    MeetingInsight,
    MeetingStatus,
    Participant,
    ProcessedEvent,
    Transcript,
    TranscriptSegment,
    TranscriptState,
    WorkspaceSubscription,
)
from app.schemas.meetings import (
    NormalizedParticipant,
    NormalizedSegment,
    NormalizedTranscript,
)
from app.services.auth_service import AuthService

logger = get_logger(__name__)


def _parse_rfc3339(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        raw = value[:-1] + "+00:00" if value.endswith("Z") else value
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def _seconds_from_meeting_start(ts: Optional[str], start: Optional[datetime]) -> Optional[float]:
    dt = _parse_rfc3339(ts)
    if not dt or not start:
        return None
    return max(0.0, (dt - start).total_seconds())


def participant_display_name(participant: dict[str, Any]) -> str:
    if "signedinUser" in participant:
        return participant["signedinUser"].get("displayName") or "Unknown"
    if "anonymousUser" in participant:
        return participant["anonymousUser"].get("displayName") or "Anonymous"
    if "phoneUser" in participant:
        return participant["phoneUser"].get("displayName") or "Phone user"
    return "Unknown"


class MeetingService:
    def __init__(self, db: Session):
        self.db = db

    def try_claim_event(
        self,
        *,
        pubsub_message_id: str,
        dedupe_key: str,
        event_type: str,
        payload: dict[str, Any],
    ) -> bool:
        """Return True if this is the first time we see the event."""
        row = ProcessedEvent(
            pubsub_message_id=pubsub_message_id or dedupe_key,
            dedupe_key=dedupe_key,
            event_type=event_type,
            payload=payload,
        )
        self.db.add(row)
        try:
            self.db.commit()
            return True
        except IntegrityError:
            self.db.rollback()
            logger.info("Duplicate event ignored dedupe_key=%s", dedupe_key)
            return False

    def resolve_google_account(
        self,
        *,
        subscription_name: Optional[str],
        transcript_name: str,
    ) -> GoogleAccount:
        if subscription_name:
            sub = (
                self.db.query(WorkspaceSubscription)
                .filter(WorkspaceSubscription.subscription_name == subscription_name)
                .one_or_none()
            )
            if sub:
                account = self.db.get(GoogleAccount, sub.google_account_id)
                if account:
                    return account

        # Fallback: only one connected account (common in single-tenant local)
        accounts = self.db.query(GoogleAccount).all()
        if len(accounts) == 1:
            return accounts[0]
        if not accounts:
            raise ValueError("No Google accounts configured to process transcript")
        # Prefer account with matching people id later; for now take most recent
        logger.warning(
            "Could not map subscription for transcript %s; using latest Google account",
            transcript_name,
        )
        return (
            self.db.query(GoogleAccount)
            .order_by(GoogleAccount.created_at.desc())
            .first()
        )

    def ingest_google_transcript(self, *, google_account_id: UUID, transcript_name: str) -> UUID:
        auth = AuthService(self.db)
        account = auth.load_account(google_account_id)
        creds = auth.credentials_for_account(account)

        existing = (
            self.db.query(Transcript)
            .filter(Transcript.google_transcript_name == transcript_name)
            .one_or_none()
        )
        if existing and existing.state == TranscriptState.READY:
            logger.info("Transcript already ingested %s", transcript_name)
            return existing.meeting_id

        conference_name = meet_api.conference_record_from_transcript_name(transcript_name)
        logger.info("Transcript ingestion started %s", transcript_name)

        meeting = (
            self.db.query(Meeting)
            .filter(Meeting.conference_record_name == conference_name)
            .one_or_none()
        )
        if not meeting:
            meeting = Meeting(
                user_id=account.user_id,
                provider="google_meet",
                conference_record_name=conference_name,
                status=MeetingStatus.TRANSCRIPT_PROCESSING,
                title="Google Meet",
            )
            self.db.add(meeting)
            self.db.flush()

        meeting.status = MeetingStatus.TRANSCRIPT_PROCESSING
        meeting.processing_error = None

        try:
            transcript_meta = meet_api.get_transcript(creds, transcript_name)
            conference = meet_api.get_conference_record(creds, conference_name)
            participants_raw = meet_api.list_participants(creds, conference_name)
            entries = meet_api.list_transcript_entries(creds, transcript_name)
        except Exception as exc:
            meeting.status = MeetingStatus.FAILED
            meeting.processing_error = f"Transcript retrieval failed: {exc}"
            self.db.commit()
            raise

        start_time = _parse_rfc3339(conference.get("startTime"))
        end_time = _parse_rfc3339(conference.get("endTime"))
        meeting.start_time = start_time or meeting.start_time
        meeting.end_time = end_time or meeting.end_time
        meeting.space_name = conference.get("space") or meeting.space_name
        if not meeting.title:
            meeting.title = "Google Meet"

        # Replace participants
        self.db.query(Participant).filter(Participant.meeting_id == meeting.id).delete()
        participant_name_map: dict[str, str] = {}
        for p in participants_raw:
            display = participant_display_name(p)
            google_user = None
            if "signedinUser" in p:
                google_user = (p["signedinUser"].get("user") or "").replace("users/", "")
            self.db.add(
                Participant(
                    meeting_id=meeting.id,
                    display_name=display,
                    google_participant_name=p.get("name"),
                    google_user_id=google_user,
                )
            )
            if p.get("name"):
                participant_name_map[p["name"]] = display

        if not existing:
            existing = Transcript(
                meeting_id=meeting.id,
                google_transcript_name=transcript_name,
                state=TranscriptState.INGESTING,
                raw_metadata=transcript_meta,
            )
            self.db.add(existing)
            self.db.flush()
        else:
            existing.state = TranscriptState.INGESTING
            existing.raw_metadata = transcript_meta
            self.db.query(TranscriptSegment).filter(TranscriptSegment.transcript_id == existing.id).delete()

        for idx, entry in enumerate(entries):
            speaker_ref = entry.get("participant")
            speaker = None
            if speaker_ref:
                # participant resource may be conferenceRecords/.../participants/...
                speaker = participant_name_map.get(speaker_ref)
                if not speaker:
                    try:
                        pdata = meet_api.get_participant(creds, speaker_ref)
                        speaker = participant_display_name(pdata)
                        participant_name_map[speaker_ref] = speaker
                    except Exception:
                        speaker = "Unknown"
            self.db.add(
                TranscriptSegment(
                    transcript_id=existing.id,
                    speaker=speaker,
                    text=entry.get("text") or "",
                    start_offset=_seconds_from_meeting_start(entry.get("startTime"), start_time),
                    end_offset=_seconds_from_meeting_start(entry.get("endTime"), start_time),
                    segment_index=idx,
                )
            )

        existing.state = TranscriptState.READY
        meeting.status = MeetingStatus.AI_PROCESSING

        insight = (
            self.db.query(MeetingInsight)
            .filter(MeetingInsight.meeting_id == meeting.id)
            .one_or_none()
        )
        if not insight:
            insight = MeetingInsight(meeting_id=meeting.id, status=InsightStatus.PENDING)
            self.db.add(insight)
        else:
            insight.status = InsightStatus.PENDING
            insight.processing_error = None

        self.db.commit()
        logger.info("Transcript stored meeting_id=%s", meeting.id)
        return meeting.id

    def build_normalized_transcript(self, meeting_id: UUID) -> NormalizedTranscript:
        meeting = (
            self.db.query(Meeting)
            .options(
                joinedload(Meeting.participants),
                joinedload(Meeting.transcripts).joinedload(Transcript.segments),
            )
            .filter(Meeting.id == meeting_id)
            .one()
        )
        transcript = next((t for t in meeting.transcripts if t.state == TranscriptState.READY), None)
        if not transcript and meeting.transcripts:
            transcript = meeting.transcripts[0]
        segments = []
        if transcript:
            for seg in sorted(transcript.segments, key=lambda s: s.segment_index):
                segments.append(
                    NormalizedSegment(
                        speaker=seg.speaker,
                        text=seg.text,
                        start=seg.start_offset,
                        end=seg.end_offset,
                    )
                )
        participants = [
            NormalizedParticipant(name=p.display_name or "Unknown") for p in meeting.participants
        ]
        return NormalizedTranscript(
            meeting_id=str(meeting.id),
            provider="google_meet",
            participants=participants,
            segments=segments,
        )

    def list_meetings(self, user_id: UUID) -> list[Meeting]:
        return (
            self.db.query(Meeting)
            .filter(Meeting.user_id == user_id)
            .order_by(Meeting.start_time.desc().nulls_last(), Meeting.created_at.desc())
            .all()
        )

    def get_meeting_for_user(self, user_id: UUID, meeting_id: UUID) -> Meeting:
        meeting = (
            self.db.query(Meeting)
            .options(joinedload(Meeting.participants))
            .filter(Meeting.id == meeting_id, Meeting.user_id == user_id)
            .one_or_none()
        )
        if not meeting:
            raise LookupError("Meeting not found")
        return meeting

    def get_transcript_for_user(self, user_id: UUID, meeting_id: UUID) -> dict[str, Any]:
        meeting = self.get_meeting_for_user(user_id, meeting_id)
        transcript = (
            self.db.query(Transcript)
            .options(joinedload(Transcript.segments))
            .filter(Transcript.meeting_id == meeting.id)
            .order_by(Transcript.created_at.desc())
            .first()
        )
        if not transcript:
            return {
                "meeting_id": meeting.id,
                "provider": "google_meet",
                "state": "MISSING",
                "segments": [],
            }
        return {
            "meeting_id": meeting.id,
            "provider": "google_meet",
            "state": transcript.state.value if hasattr(transcript.state, "value") else str(transcript.state),
            "segments": [
                {
                    "speaker": s.speaker,
                    "text": s.text,
                    "start": s.start_offset,
                    "end": s.end_offset,
                    "index": s.segment_index,
                }
                for s in sorted(transcript.segments, key=lambda x: x.segment_index)
            ],
        }

    def get_insights_for_user(self, user_id: UUID, meeting_id: UUID) -> dict[str, Any]:
        meeting = self.get_meeting_for_user(user_id, meeting_id)
        insight = (
            self.db.query(MeetingInsight)
            .filter(MeetingInsight.meeting_id == meeting.id)
            .one_or_none()
        )
        if not insight:
            return {
                "meeting_id": meeting.id,
                "status": "PENDING",
                "summary": None,
                "key_points": [],
                "decisions": [],
                "action_items": [],
                "open_questions": [],
                "processing_error": None,
            }
        return {
            "meeting_id": meeting.id,
            "status": insight.status.value if hasattr(insight.status, "value") else str(insight.status),
            "summary": insight.summary,
            "key_points": insight.key_points or [],
            "decisions": insight.decisions or [],
            "action_items": insight.action_items or [],
            "open_questions": insight.open_questions or [],
            "processing_error": insight.processing_error,
        }

    def save_insights(self, meeting_id: UUID, payload: dict[str, Any], *, error: Optional[str] = None) -> None:
        meeting = self.db.get(Meeting, meeting_id)
        insight = (
            self.db.query(MeetingInsight)
            .filter(MeetingInsight.meeting_id == meeting_id)
            .one_or_none()
        )
        if not insight:
            insight = MeetingInsight(meeting_id=meeting_id)
            self.db.add(insight)

        if error:
            insight.status = InsightStatus.FAILED
            insight.processing_error = error
            if meeting:
                meeting.status = MeetingStatus.FAILED
                meeting.processing_error = error
        else:
            insight.summary = payload.get("summary") or ""
            insight.key_points = payload.get("key_points") or []
            insight.decisions = payload.get("decisions") or []
            insight.action_items = payload.get("action_items") or []
            insight.open_questions = payload.get("open_questions") or []
            insight.status = InsightStatus.COMPLETED
            insight.processing_error = None
            if meeting:
                meeting.status = MeetingStatus.COMPLETED
                meeting.processing_error = None
        self.db.commit()
