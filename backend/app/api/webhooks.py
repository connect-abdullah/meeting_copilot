from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.core.response import ok
from app.db.session import get_db
from app.integrations.google import pubsub as pubsub_util
from app.services.meeting_service import MeetingService
from app.workers.tasks import ingest_google_transcript

logger = get_logger(__name__)
router = APIRouter(prefix="/webhooks/google", tags=["webhooks"])


@router.post("/pubsub")
async def google_pubsub_webhook(request: Request, db: Session = Depends(get_db)):
    auth_header = request.headers.get("Authorization")
    if not pubsub_util.verify_pubsub_oidc(auth_header):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Pub/Sub token")

    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Malformed Pub/Sub body") from exc

    try:
        decoded = pubsub_util.decode_pubsub_push(body)
    except ValueError as exc:
        logger.error("Pub/Sub message malformed: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    payload = decoded["payload"]
    attributes = decoded["attributes"]
    event_type = pubsub_util.extract_event_type(payload, attributes)
    logger.info("Pub/Sub event received type=%s message_id=%s", event_type, decoded["message_id"])

    if not pubsub_util.is_transcript_generated_event(event_type):
        return ok({"ignored": True, "event_type": event_type})

    transcript_name = pubsub_util.extract_transcript_resource(payload)
    if not transcript_name:
        logger.error("Transcript event missing resource")
        raise HTTPException(status_code=400, detail="Missing transcript resource")

    service = MeetingService(db)
    dedupe_key = f"{event_type}:{transcript_name}"
    claimed = service.try_claim_event(
        pubsub_message_id=decoded["message_id"] or dedupe_key,
        dedupe_key=dedupe_key,
        event_type=event_type,
        payload=payload,
    )
    if not claimed:
        return ok({"duplicate": True})

    subscription_name = pubsub_util.extract_subscription_name(attributes, decoded.get("subscription"))
    try:
        account = service.resolve_google_account(
            subscription_name=subscription_name,
            transcript_name=transcript_name,
        )
    except ValueError as exc:
        logger.error("Could not resolve Google account: %s", exc)
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    ingest_google_transcript.delay(str(account.id), transcript_name)
    logger.info("Queued transcript ingestion for %s", transcript_name)
    return ok({"queued": True, "transcript": transcript_name})
