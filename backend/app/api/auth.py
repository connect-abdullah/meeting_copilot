from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, new_csrf_token, new_oauth_state
from app.core.auth import create_session_token
from app.core.config import settings
from app.core.logging import get_logger
from app.core.response import ok
from app.db.session import get_db
from app.integrations.google import oauth as google_oauth
from app.models import User
from app.services.auth_service import AuthService

logger = get_logger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

OAUTH_STATE_COOKIE = "oauth_state"


@router.get("/google")
def google_auth_start(response: Response):
    if not settings.google_client_id or not settings.google_client_secret:
        raise HTTPException(status_code=500, detail="Google OAuth is not configured")
    state = new_oauth_state()
    url = google_oauth.build_authorize_url(state)
    redirect = RedirectResponse(url=url, status_code=status.HTTP_302_FOUND)
    redirect.set_cookie(
        key=OAUTH_STATE_COOKIE,
        value=state,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=600,
        path="/",
    )
    return redirect


@router.get("/google/callback")
def google_auth_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
):
    if error:
        logger.error("Google OAuth failed: %s", error)
        return RedirectResponse(f"{settings.frontend_url}/?error=oauth_failed")
    if not code or not state:
        return RedirectResponse(f"{settings.frontend_url}/?error=missing_code")

    cookie_state = request.cookies.get(OAUTH_STATE_COOKIE)
    if not cookie_state or cookie_state != state:
        logger.error("OAuth state mismatch")
        return RedirectResponse(f"{settings.frontend_url}/?error=invalid_state")

    try:
        token_response = google_oauth.exchange_code(code)
        access_token = token_response.get("access_token")
        if not access_token:
            raise ValueError("Token response missing access_token")
        userinfo = google_oauth.fetch_userinfo(access_token)
        people_id = google_oauth.fetch_people_me_id(access_token)
        auth = AuthService(db)
        user, account = auth.upsert_user_from_google(
            token_response=token_response,
            userinfo=userinfo,
            people_id=people_id,
        )
        try:
            auth.ensure_workspace_subscription(account)
        except Exception as exc:
            logger.error("Subscription created failed: %s", exc)
        session_token = create_session_token(user_id=str(user.id), email=user.email)
        redirect = RedirectResponse(f"{settings.frontend_url}/dashboard", status_code=status.HTTP_302_FOUND)
        redirect.delete_cookie(OAUTH_STATE_COOKIE, path="/")
        redirect.set_cookie(
            key=settings.access_cookie_name,
            value=session_token,
            httponly=True,
            secure=settings.cookie_secure,
            samesite=settings.cookie_samesite,
            max_age=settings.access_token_expire_minutes * 60,
            path="/",
        )
        redirect.set_cookie(
            key=settings.csrf_cookie_name,
            value=new_csrf_token(),
            httponly=False,
            secure=settings.cookie_secure,
            samesite=settings.cookie_samesite,
            max_age=settings.access_token_expire_minutes * 60,
            path="/",
        )
        return redirect
    except Exception as exc:
        logger.exception("Google OAuth callback failed: %s", exc)
        return RedirectResponse(f"{settings.frontend_url}/?error=oauth_failed")


@router.get("/me")
def auth_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    payload = AuthService(db).get_me_payload(user)
    return ok(payload)


@router.post("/logout")
def auth_logout(response: Response):
    response = Response(content='{"success":true,"message":"Logged out","data":null,"errors":null}', media_type="application/json")
    response.delete_cookie(settings.access_cookie_name, path="/")
    response.delete_cookie(settings.csrf_cookie_name, path="/")
    return response
