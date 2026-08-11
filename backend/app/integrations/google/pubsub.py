from __future__ import annotations

import base64
import json
from typing import Any, Optional

from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

TRANSCRIPT_FILE_GENERATED = "google.workspace.meet.transcript.v2.fileGenerated"


def decode_pubsub_push(body: dict[str, Any]) -> dict[str, Any]:
    message = body.get("message") or {}
    data_b64 = message.get("data")
    if not data_b64:
        raise ValueError("Pub/Sub message missing data")
    raw = base64.b64decode(data_b64)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError("Pub/Sub data is not valid JSON") from exc
    return {
        "message_id": message.get("messageId") or message.get("message_id") or "",
        "attributes": message.get("attributes") or {},
        "publish_time": message.get("publishTime") or message.get("publish_time"),
        "payload": payload,
        "subscription": body.get("subscription"),
    }


def extract_event_type(payload: dict[str, Any], attributes: dict[str, Any]) -> str:
    return (
        attributes.get("ce-type")
        or attributes.get("type")
        or payload.get("type")
        or ""
    )


def extract_transcript_resource(payload: dict[str, Any]) -> Optional[str]:
    # CloudEvent data may nest under "data" or be the payload itself
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    transcript = (data or {}).get("transcript") or {}
    name = transcript.get("name")
    if name:
        return name
    # Sometimes resource is at top-level
    if isinstance(data, dict) and "name" in data and "/transcripts/" in str(data.get("name")):
        return data["name"]
    return None


def extract_subscription_name(attributes: dict[str, Any], subscription_field: Optional[str]) -> Optional[str]:
    source = attributes.get("ce-source") or attributes.get("source") or ""
    # //workspaceevents.googleapis.com/subscriptions/{id}
    if "subscriptions/" in source:
        idx = source.find("subscriptions/")
        return source[idx:]
    if subscription_field and "subscriptions/" in subscription_field:
        # projects/.../subscriptions/... is Pub/Sub sub, not WSE
        return None
    return None


def verify_pubsub_oidc(authorization_header: Optional[str], *, skip_in_dev: bool = True) -> bool:
    """Validate Google-signed OIDC token for Pub/Sub push."""
    if not authorization_header:
        if settings.app_env == "development" and skip_in_dev:
            logger.warning("Pub/Sub OIDC missing; allowing in development")
            return True
        return False
    if not authorization_header.lower().startswith("bearer "):
        return False
    token = authorization_header.split(" ", 1)[1].strip()
    try:
        claim = id_token.verify_oauth2_token(
            token,
            google_requests.Request(),
            audience=settings.webhook_audience,
        )
        email = claim.get("email", "")
        if claim.get("email_verified") and email.endswith(".gserviceaccount.com"):
            return True
        # Accept Google Pub/Sub push service accounts
        return bool(claim.get("iss") in ("https://accounts.google.com", "accounts.google.com"))
    except Exception as exc:
        if settings.app_env == "development" and skip_in_dev:
            logger.warning("Pub/Sub OIDC verification failed in development: %s", exc)
            return True
        logger.error("Pub/Sub OIDC verification failed: %s", exc)
        return False


def is_transcript_generated_event(event_type: str) -> bool:
    return event_type == TRANSCRIPT_FILE_GENERATED
