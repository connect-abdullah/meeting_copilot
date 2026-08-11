from __future__ import annotations

from typing import Any, Optional

import httpx
from google.oauth2.credentials import Credentials

from app.core.logging import get_logger

logger = get_logger(__name__)

MEET_BASE = "https://meet.googleapis.com/v2"


def _headers(creds: Credentials) -> dict[str, str]:
    return {"Authorization": f"Bearer {creds.token}"}


def get_transcript(creds: Credentials, transcript_name: str) -> dict[str, Any]:
    with httpx.Client(timeout=60.0) as client:
        resp = client.get(f"{MEET_BASE}/{transcript_name}", headers=_headers(creds))
        resp.raise_for_status()
        return resp.json()


def list_transcript_entries(creds: Credentials, transcript_name: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    page_token: Optional[str] = None
    with httpx.Client(timeout=60.0) as client:
        while True:
            params: dict[str, Any] = {"pageSize": 100}
            if page_token:
                params["pageToken"] = page_token
            resp = client.get(
                f"{MEET_BASE}/{transcript_name}/entries",
                headers=_headers(creds),
                params=params,
            )
            resp.raise_for_status()
            data = resp.json()
            entries.extend(data.get("transcriptEntries") or [])
            page_token = data.get("nextPageToken")
            if not page_token:
                break
    logger.info("Retrieved %s transcript entries for %s", len(entries), transcript_name)
    return entries


def get_conference_record(creds: Credentials, conference_record_name: str) -> dict[str, Any]:
    with httpx.Client(timeout=60.0) as client:
        resp = client.get(f"{MEET_BASE}/{conference_record_name}", headers=_headers(creds))
        resp.raise_for_status()
        return resp.json()


def list_participants(creds: Credentials, conference_record_name: str) -> list[dict[str, Any]]:
    participants: list[dict[str, Any]] = []
    page_token: Optional[str] = None
    with httpx.Client(timeout=60.0) as client:
        while True:
            params: dict[str, Any] = {"pageSize": 100}
            if page_token:
                params["pageToken"] = page_token
            resp = client.get(
                f"{MEET_BASE}/{conference_record_name}/participants",
                headers=_headers(creds),
                params=params,
            )
            resp.raise_for_status()
            data = resp.json()
            participants.extend(data.get("participants") or [])
            page_token = data.get("nextPageToken")
            if not page_token:
                break
    return participants


def get_participant(creds: Credentials, participant_name: str) -> dict[str, Any]:
    with httpx.Client(timeout=60.0) as client:
        resp = client.get(f"{MEET_BASE}/{participant_name}", headers=_headers(creds))
        resp.raise_for_status()
        return resp.json()


def conference_record_from_transcript_name(transcript_name: str) -> str:
    # conferenceRecords/{id}/transcripts/{tid}
    parts = transcript_name.split("/")
    if len(parts) < 4 or parts[0] != "conferenceRecords" or parts[2] != "transcripts":
        raise ValueError(f"Invalid transcript resource name: {transcript_name}")
    return f"conferenceRecords/{parts[1]}"
