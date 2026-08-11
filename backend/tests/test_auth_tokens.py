from app.core.auth import create_session_token, verify_session_token
from app.api.deps import new_oauth_state


def test_oauth_state_unique():
    a = new_oauth_state()
    b = new_oauth_state()
    assert a != b
    assert len(a) > 10


def test_session_token_roundtrip():
    token = create_session_token(user_id="11111111-1111-1111-1111-111111111111", email="a@example.com")
    payload = verify_session_token(token)
    assert payload["email"] == "a@example.com"
    assert payload["type"] == "access"
