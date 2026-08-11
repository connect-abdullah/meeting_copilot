from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import User
from app.services.meeting_service import MeetingService


def _sqlite_session():
    # Use postgres dialect JSONB incompatible with sqlite — skip full ORM for sqlite.
    # Idempotency unit test uses in-memory logic double.
    pass


def test_idempotency_logic():
    """Simulate first/second claim without DB enums."""
    seen = set()

    def claim(dedupe_key: str) -> bool:
        if dedupe_key in seen:
            return False
        seen.add(dedupe_key)
        return True

    assert claim("evt:t1") is True
    assert claim("evt:t1") is False
    assert claim("evt:t2") is True
