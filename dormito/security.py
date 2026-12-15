import secrets
from hashlib import sha256

from pwdlib import PasswordHash

password_hash = PasswordHash.recommended()
# Проверка неизвестного email требует столько же работы, сколько проверка пароля.
dummy_hash = password_hash.hash(secrets.token_urlsafe(32))


def verify_password(password: str, stored_hash: str | None) -> bool:
    valid = password_hash.verify(password, stored_hash or dummy_hash)
    return stored_hash is not None and valid


def token_digest(token: str) -> str:
    # В базе хранится отпечаток токена, который нельзя предъявить вместо токена.
    return sha256(token.encode("utf-8")).hexdigest()
