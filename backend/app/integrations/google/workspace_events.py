from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

import httpx
from google.oauth2.credentials import Credentials

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

WORKSPACE_EVENTS_BASE = "https://workspaceevents.googleapis.com/v1"

DEFAULT_EVENT_TYPES = [
    "google.workspace.meet.conference.v2.started",
    "google.workspace.meet.conference.v2.ended",
    "google.workspace.meet.transcript.v2.fileGenerated",
]


def _auth_headers(creds: Credentials) -> dict[str, str]:
    if not creds.valid:
        raise ValueError("Google credentials invalid")
    return {"Authorization": f"Bearer {creds.token}", "Content-Type": "application/json"}


def create_user_subscription(
    creds: Credentials,
    *,
    people_user_id: str,
    event_types: Optional[list[str]] = None,
) -> dict[str, Any]:
    body = {
        "targetResource": f"//cloudidentity.googleapis.com/users/{people_user_id}",
        "eventTypes": event_types or DEFAULT_EVENT_TYPES,
        "payloadOptions": {"includeResource": False},
        "notificationEndpoint": {"pubsubTopic": settings.pubsub_topic_path},
        "ttl": "0s",
    }
    logger.info("Creating Workspace Events subscription for user target")
    with httpx.Client(timeout=60.0) as client:
        resp = client.post(
            f"{WORKSPACE_EVENTS_BASE}/subscriptions",
            headers=_auth_headers(creds),
            json=body,
        )
        if resp.status_code == 409:
            # ALREADY_EXISTS — try to list and return existing if possible
            logger.info("Subscription already exists for target resource")
            return {"already_exists": True, "raw": resp.json()}
        resp.raise_for_status()
        return resp.json()


def get_operation(creds: Credentials, operation_name: str) -> dict[str, Any]:
    with httpx.Client(timeout=60.0) as client:
        resp = client.get(
            f"{WORKSPACE_EVENTS_BASE}/{operation_name}",
            headers=_auth_headers(creds),
        )
        resp.raise_for_status()
        return resp.json()


def wait_for_subscription(creds: Credentials, operation: dict[str, Any], *, max_polls: int = 20) -> dict[str, Any]:
    """Workspace Events create returns a long-running operation."""
    if operation.get("done") and "response" in operation:
        return operation["response"]
    name = operation.get("name")
    if not name:
        # Direct subscription resource
        if operation.get("name", "").startswith("subscriptions/"):
            return operation
        return operation

    import time

    for _ in range(max_polls):
        op = get_operation(creds, name)
        if op.get("done"):
            if "error" in op:
                raise RuntimeError(f"Subscription operation failed: {op['error']}")
            return op.get("response") or op
        time.sleep(1.0)
    raise TimeoutError("Timed out waiting for Workspace Events subscription")


def renew_subscription(creds: Credentials, subscription_name: str) -> dict[str, Any]:
    logger.info("Renewing Workspace Events subscription %s", subscription_name)
    with httpx.Client(timeout=60.0) as client:
        resp = client.patch(
            f"{WORKSPACE_EVENTS_BASE}/{subscription_name}",
            headers=_auth_headers(creds),
            params={"updateMask": "ttl"},
            json={"ttl": "0s"},
        )
        resp.raise_for_status()
        return resp.json()


def parse_expire_time(subscription: dict[str, Any]) -> Optional[datetime]:
    raw = subscription.get("expireTime")
    if not raw:
        return None
    try:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        return datetime.fromisoformat(raw)
    except Exception:
        return None


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt
