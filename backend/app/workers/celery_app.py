from app.core.config import settings
from celery import Celery

celery_app = Celery(
    "meeting_copilot",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "app.workers.tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        "renew-workspace-subscriptions": {
            "task": "app.workers.tasks.renew_workspace_subscriptions",
            "schedule": 60 * 60 * 12,  # every 12 hours
        },
    },
)
