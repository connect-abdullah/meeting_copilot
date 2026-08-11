from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import urlencode

import httpx
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2.credentials import Credentials

from app.core.config import settings
from app.core.logging import get_logger
from app.core.security import decrypt_text, encrypt_text

logger = get_logger(__name__)

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"
PEOPLE_ME_URL = "https://people.googleapis.com/v1/people/me"


def build_authorize_url(state: str) -> str:
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": " ".join(settings.google_oauth_scopes),
        "access_type": "offline",
        "include_granted_scopes": "true",
        "prompt": "consent",
        "state": state,
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


def exchange_code(code: str) -> dict[str, Any]:
    data = {
        "code": code,
        "client_id": settings.google_client_id,
        "client_secret": settings.google_client_secret,
        "redirect_uri": settings.google_redirect_uri,
        "grant_type": "authorization_code",
    }
    with httpx.Client(timeout=30.0) as client:
        resp = client.post(GOOGLE_TOKEN_URL, data=data)
        resp.raise_for_status()
        return resp.json()


def fetch_userinfo(access_token: str) -> dict[str, Any]:
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(GOOGLE_USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"})
        resp.raise_for_status()
        return resp.json()


def fetch_people_me_id(access_token: str) -> Optional[str]:
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(
            PEOPLE_ME_URL,
            params={"personFields": "names,emailAddresses"},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        resp.raise_for_status()
        data = resp.json()
    resource_name = data.get("resourceName") or ""
    if resource_name.startswith("people/"):
        return resource_name[len("people/") :]
    return resource_name or None


def encrypt_token_pair(
    access_token: Optional[str],
    refresh_token: Optional[str],
    expires_in: Optional[int] = None,
) -> dict[str, Any]:
    expiry = None
    if expires_in:
        expiry = datetime.now(timezone.utc).timestamp() + int(expires_in)
        expiry = datetime.fromtimestamp(expiry, tz=timezone.utc)
    return {
        "encrypted_access_token": encrypt_text(access_token) if access_token else None,
        "encrypted_refresh_token": encrypt_text(refresh_token) if refresh_token else None,
        "token_expiry": expiry,
    }


def build_credentials(
    *,
    encrypted_access_token: Optional[str],
    encrypted_refresh_token: Optional[str],
    token_expiry: Optional[datetime],
    scopes: Optional[str],
) -> Credentials:
    token = decrypt_text(encrypted_access_token) if encrypted_access_token else None
    refresh = decrypt_text(encrypted_refresh_token) if encrypted_refresh_token else None
    scope_list = [s for s in (scopes or "").split(" ") if s] or settings.google_oauth_scopes
    creds = Credentials(
        token=token,
        refresh_token=refresh,
        token_uri=GOOGLE_TOKEN_URL,
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        scopes=scope_list,
        expiry=token_expiry.replace(tzinfo=None) if token_expiry else None,
    )
    if not creds.valid:
        if creds.expired and creds.refresh_token:
            logger.info("Refreshing Google access token")
            creds.refresh(GoogleAuthRequest())
        else:
            raise ValueError("Google credentials are invalid and cannot be refreshed")
    return creds


def persist_refreshed_tokens(creds: Credentials) -> dict[str, Any]:
    expiry = None
    if creds.expiry:
        expiry = creds.expiry.replace(tzinfo=timezone.utc) if creds.expiry.tzinfo is None else creds.expiry
    return {
        "encrypted_access_token": encrypt_text(creds.token) if creds.token else None,
        "encrypted_refresh_token": encrypt_text(creds.refresh_token) if creds.refresh_token else None,
        "token_expiry": expiry,
    }
