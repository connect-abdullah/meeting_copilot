from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import get_logger
from app.integrations.google import oauth as google_oauth
from app.integrations.google import workspace_events as wse
from app.models import (
    GoogleAccount,
    SubscriptionStatus,
    User,
    WorkspaceSubscription,
)

logger = get_logger(__name__)


class AuthService:
    def __init__(self, db: Session):
        self.db = db

    def upsert_user_from_google(
        self,
        *,
        token_response: dict[str, Any],
        userinfo: dict[str, Any],
        people_id: Optional[str],
    ) -> tuple[User, GoogleAccount]:
        email = userinfo.get("email")
        if not email:
            raise ValueError("Google userinfo missing email")
        google_sub = userinfo.get("sub")
        if not google_sub:
            raise ValueError("Google userinfo missing sub")

        user = self.db.query(User).filter(User.email == email).one_or_none()
        if not user:
            user = User(email=email, name=userinfo.get("name"))
            self.db.add(user)
            self.db.flush()
        else:
            user.name = userinfo.get("name") or user.name

        account = (
            self.db.query(GoogleAccount)
            .filter(GoogleAccount.google_sub == google_sub)
            .one_or_none()
        )
        encrypted = google_oauth.encrypt_token_pair(
            token_response.get("access_token"),
            token_response.get("refresh_token"),
            token_response.get("expires_in"),
        )
        scopes = token_response.get("scope") or " ".join(settings.google_oauth_scopes)

        if not account:
            account = GoogleAccount(
                user_id=user.id,
                google_sub=google_sub,
                google_email=email,
                people_resource_id=people_id,
                scopes=scopes,
                **encrypted,
            )
            self.db.add(account)
        else:
            account.user_id = user.id
            account.google_email = email
            account.people_resource_id = people_id or account.people_resource_id
            account.scopes = scopes
            account.encrypted_access_token = encrypted["encrypted_access_token"] or account.encrypted_access_token
            if encrypted["encrypted_refresh_token"]:
                account.encrypted_refresh_token = encrypted["encrypted_refresh_token"]
            account.token_expiry = encrypted["token_expiry"] or account.token_expiry

        self.db.commit()
        self.db.refresh(user)
        self.db.refresh(account)
        logger.info("OAuth connected for user_id=%s", user.id)
        return user, account

    def ensure_workspace_subscription(self, account: GoogleAccount) -> WorkspaceSubscription:
        if not account.people_resource_id:
            raise ValueError("Missing People API user id for Workspace Events subscription")
        if not account.encrypted_refresh_token and not account.encrypted_access_token:
            raise ValueError("Missing Google tokens")

        creds = google_oauth.build_credentials(
            encrypted_access_token=account.encrypted_access_token,
            encrypted_refresh_token=account.encrypted_refresh_token,
            token_expiry=account.token_expiry,
            scopes=account.scopes,
        )
        # Persist refreshed tokens if needed
        refreshed = google_oauth.persist_refreshed_tokens(creds)
        account.encrypted_access_token = refreshed["encrypted_access_token"] or account.encrypted_access_token
        if refreshed["encrypted_refresh_token"]:
            account.encrypted_refresh_token = refreshed["encrypted_refresh_token"]
        account.token_expiry = refreshed["token_expiry"] or account.token_expiry

        existing = (
            self.db.query(WorkspaceSubscription)
            .filter(
                WorkspaceSubscription.google_account_id == account.id,
                WorkspaceSubscription.status == SubscriptionStatus.ACTIVE,
            )
            .order_by(WorkspaceSubscription.created_at.desc())
            .first()
        )
        if existing and existing.expire_time and existing.expire_time > datetime.now(timezone.utc):
            logger.info("Reusing active Workspace Events subscription %s", existing.subscription_name)
            return existing

        operation = wse.create_user_subscription(creds, people_user_id=account.people_resource_id)
        if operation.get("already_exists"):
            # Keep a placeholder record if we cannot resolve the name
            if existing:
                return existing
            sub = WorkspaceSubscription(
                google_account_id=account.id,
                subscription_name=f"subscriptions/existing-{account.id}",
                target_resource=f"//cloudidentity.googleapis.com/users/{account.people_resource_id}",
                event_types=wse.DEFAULT_EVENT_TYPES,
                status=SubscriptionStatus.ACTIVE,
            )
            self.db.add(sub)
            self.db.commit()
            self.db.refresh(sub)
            return sub

        subscription = wse.wait_for_subscription(creds, operation)
        name = subscription.get("name")
        if not name:
            raise RuntimeError("Workspace Events subscription response missing name")

        sub = (
            self.db.query(WorkspaceSubscription)
            .filter(WorkspaceSubscription.subscription_name == name)
            .one_or_none()
        )
        if not sub:
            sub = WorkspaceSubscription(
                google_account_id=account.id,
                subscription_name=name,
                subscription_uid=subscription.get("uid"),
                target_resource=subscription.get("targetResource")
                or f"//cloudidentity.googleapis.com/users/{account.people_resource_id}",
                event_types=subscription.get("eventTypes") or wse.DEFAULT_EVENT_TYPES,
                expire_time=wse.parse_expire_time(subscription),
                status=SubscriptionStatus.ACTIVE,
            )
            self.db.add(sub)
        else:
            sub.expire_time = wse.parse_expire_time(subscription) or sub.expire_time
            sub.status = SubscriptionStatus.ACTIVE
            sub.event_types = subscription.get("eventTypes") or sub.event_types

        self.db.commit()
        self.db.refresh(sub)
        logger.info("Subscription created %s", sub.subscription_name)
        return sub

    def get_me_payload(self, user: User) -> dict[str, Any]:
        account = (
            self.db.query(GoogleAccount)
            .filter(GoogleAccount.user_id == user.id)
            .order_by(GoogleAccount.created_at.desc())
            .first()
        )
        sub_status = None
        if account:
            sub = (
                self.db.query(WorkspaceSubscription)
                .filter(WorkspaceSubscription.google_account_id == account.id)
                .order_by(WorkspaceSubscription.created_at.desc())
                .first()
            )
            if sub:
                sub_status = sub.status.value if hasattr(sub.status, "value") else str(sub.status)
        return {
            "id": str(user.id),
            "email": user.email,
            "name": user.name,
            "google_connected": account is not None,
            "subscription_status": sub_status,
        }

    def load_account(self, account_id: UUID) -> GoogleAccount:
        account = self.db.get(GoogleAccount, account_id)
        if not account:
            raise ValueError("Google account not found")
        return account

    def credentials_for_account(self, account: GoogleAccount):
        creds = google_oauth.build_credentials(
            encrypted_access_token=account.encrypted_access_token,
            encrypted_refresh_token=account.encrypted_refresh_token,
            token_expiry=account.token_expiry,
            scopes=account.scopes,
        )
        refreshed = google_oauth.persist_refreshed_tokens(creds)
        account.encrypted_access_token = refreshed["encrypted_access_token"] or account.encrypted_access_token
        if refreshed["encrypted_refresh_token"]:
            account.encrypted_refresh_token = refreshed["encrypted_refresh_token"]
        account.token_expiry = refreshed["token_expiry"] or account.token_expiry
        self.db.commit()
        return creds
