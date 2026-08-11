from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from celery.exceptions import MaxRetriesExceededError

from app.core.logging import get_logger
from app.db.session import SessionLocal
from app.integrations.google import workspace_events as wse
from app.models import GoogleAccount, Meeting, MeetingStatus, SubscriptionStatus, WorkspaceSubscription
from app.services.ai_service import process_normalized_transcript
from app.services.auth_service import AuthService
from app.services.meeting_service import MeetingService
from app.workers.celery_app import celery_app

logger = get_logger(__name__)


def _is_retryable(exc: Exception) -> bool:
    msg = str(exc).lower()
    permanent_markers = [
        "invalid_grant",
        "not found",
        "404",
        "permission denied",
        "ai output invalid",
        "missing people",
    ]
    return not any(m in msg for m in permanent_markers)


@celery_app.task(
    name="INGEST_GOOGLE_TRANSCRIPT",
    bind=True,
    max_retries=5,
    default_retry_delay=30,
)
def ingest_google_transcript(self, google_account_id: str, transcript_name: str) -> str:
    db = SessionLocal()
    try:
        service = MeetingService(db)
        meeting_id = service.ingest_google_transcript(
            google_account_id=UUID(google_account_id),
            transcript_name=transcript_name,
        )
        process_meeting.delay(str(meeting_id))
        return str(meeting_id)
    except Exception as exc:
        logger.exception("Transcript ingestion failed: %s", exc)
        if _is_retryable(exc):
            try:
                raise self.retry(exc=exc)
            except MaxRetriesExceededError:
                pass
        raise
    finally:
        db.close()


@celery_app.task(
    name="PROCESS_MEETING",
    bind=True,
    max_retries=4,
    default_retry_delay=20,
)
def process_meeting(self, meeting_id: str) -> str:
    db = SessionLocal()
    meeting_uuid = UUID(meeting_id)
    try:
        service = MeetingService(db)
        meeting = db.get(Meeting, meeting_uuid)
        if not meeting:
            raise ValueError("Meeting not found")
        meeting.status = MeetingStatus.AI_PROCESSING
        db.commit()

        normalized = service.build_normalized_transcript(meeting_uuid)
        insights = process_normalized_transcript(normalized)
        service.save_insights(meeting_uuid, insights.model_dump())
        return meeting_id
    except Exception as exc:
        logger.exception("AI processing failed: %s", exc)
        service = MeetingService(db)
        if _is_retryable(exc):
            try:
                raise self.retry(exc=exc)
            except MaxRetriesExceededError:
                service.save_insights(meeting_uuid, {}, error=str(exc))
        else:
            service.save_insights(meeting_uuid, {}, error=str(exc))
        raise
    finally:
        db.close()


@celery_app.task(name="renew_workspace_subscriptions")
def renew_workspace_subscriptions() -> int:
    db = SessionLocal()
    renewed = 0
    try:
        threshold = datetime.now(timezone.utc) + timedelta(hours=24)
        subs = (
            db.query(WorkspaceSubscription)
            .filter(WorkspaceSubscription.status == SubscriptionStatus.ACTIVE)
            .all()
        )
        auth = AuthService(db)
        for sub in subs:
            if sub.expire_time and sub.expire_time > threshold:
                continue
            account = db.get(GoogleAccount, sub.google_account_id)
            if not account:
                continue
            try:
                creds = auth.credentials_for_account(account)
                operation = wse.renew_subscription(creds, sub.subscription_name)
                subscription = (
                    wse.wait_for_subscription(creds, operation)
                    if isinstance(operation, dict) and operation.get("name") and not operation.get("expireTime")
                    else operation
                )
                if isinstance(subscription, dict):
                    sub.expire_time = wse.parse_expire_time(subscription) or sub.expire_time
                sub.status = SubscriptionStatus.ACTIVE
                renewed += 1
                logger.info("Subscription renewed %s", sub.subscription_name)
            except Exception as exc:
                logger.error("Failed to renew subscription %s: %s", sub.subscription_name, exc)
                sub.status = SubscriptionStatus.FAILED
        db.commit()
        return renewed
    finally:
        db.close()
