import secrets

from dormito.security import password_hash, token_digest, verify_password


def test_password_verification_requires_an_account_and_matching_password() -> None:
    password = secrets.token_urlsafe(24)
    stored = password_hash.hash(password)
    assert verify_password(password, stored)
    assert not verify_password(password, None)
    assert not verify_password(secrets.token_urlsafe(24), stored)


def test_token_digest_is_repeatable_and_does_not_contain_the_token() -> None:
    token = secrets.token_urlsafe(32)
    digest = token_digest(token)
    assert len(digest) == 64
    assert digest == token_digest(token)
    assert digest != token_digest(token + "a")
    assert token not in digest


def test_argon2_uses_a_different_salt_for_each_hash(password: str) -> None:
    first = password_hash.hash(password)
    second = password_hash.hash(password)
    assert first.startswith("$argon2id$")
    assert first != second
    assert password_hash.verify(password, first)
    assert password_hash.verify(password, second)
    assert not password_hash.verify(password + "wrong", first)
