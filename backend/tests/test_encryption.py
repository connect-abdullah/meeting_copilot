from app.core.security import encrypt_text, decrypt_text


def test_encrypt_decrypt_roundtrip():
    token = "ya29.secret-refresh-token"
    cipher = encrypt_text(token)
    assert cipher != token
    assert decrypt_text(cipher) == token
