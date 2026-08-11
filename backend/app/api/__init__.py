from fastapi import APIRouter

from app.api import auth, meetings, webhooks
from app.core.response import ok

api_router = APIRouter(prefix="/api")


@api_router.get("/health")
def health():
    return ok({"status": "healthy"})


api_router.include_router(auth.router)
api_router.include_router(meetings.router)
api_router.include_router(webhooks.router)
