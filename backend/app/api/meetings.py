from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.response import ok
from app.db.session import get_db
from app.models import User
from app.services.meeting_service import MeetingService

router = APIRouter(prefix="/meetings", tags=["meetings"])


@router.get("")
def list_meetings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    meetings = MeetingService(db).list_meetings(user.id)
    data = [
        {
            "id": str(m.id),
            "title": m.title,
            "start_time": m.start_time.isoformat() if m.start_time else None,
            "end_time": m.end_time.isoformat() if m.end_time else None,
            "status": m.status.value if hasattr(m.status, "value") else str(m.status),
            "provider": m.provider,
            "processing_error": m.processing_error,
        }
        for m in meetings
    ]
    return ok(data)


@router.get("/{meeting_id}")
def get_meeting(meeting_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        m = MeetingService(db).get_meeting_for_user(user.id, meeting_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return ok(
        {
            "id": str(m.id),
            "title": m.title,
            "start_time": m.start_time.isoformat() if m.start_time else None,
            "end_time": m.end_time.isoformat() if m.end_time else None,
            "status": m.status.value if hasattr(m.status, "value") else str(m.status),
            "provider": m.provider,
            "processing_error": m.processing_error,
            "conference_record_name": m.conference_record_name,
            "participants": [
                {"id": str(p.id), "display_name": p.display_name} for p in m.participants
            ],
        }
    )


@router.get("/{meeting_id}/transcript")
def get_transcript(meeting_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        data = MeetingService(db).get_transcript_for_user(user.id, meeting_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    data["meeting_id"] = str(data["meeting_id"])
    return ok(data)


@router.get("/{meeting_id}/insights")
def get_insights(meeting_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        data = MeetingService(db).get_insights_for_user(user.id, meeting_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    data["meeting_id"] = str(data["meeting_id"])
    return ok(data)
