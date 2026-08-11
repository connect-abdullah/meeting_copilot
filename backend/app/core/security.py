import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


def _derive_fernet_key(raw: str) -> bytes:
    """Accept a Fernet key or derive one from an arbitrary secret string."""
    raw = (raw or "").strip()
    if not raw:
        # Deterministic fallback for local/dev only — never use in production without env.
        raw = settings.session_secret or "dev-insecure-encryption-key"
        logger.warning("TOKEN_ENCRYPTION_KEY missing; deriving from SESSION_SECRET")
    try:
        Fernet(raw.encode("utf-8") if isinstance(raw, str) else raw)
        return raw.encode("utf-8") if isinstance(raw, str) else raw
    except Exception:
        digest = hashlib.sha256(raw.encode("utf-8")).digest()
        return base64.urlsafe_b64encode(digest)


def get_fernet() -> Fernet:
    return Fernet(_derive_fernet_key(settings.token_encryption_key))


def encrypt_text(plaintext: str) -> str:
    return get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_text(ciphertext: str) -> str:
    try:
        return get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Failed to decrypt token") from exc
