from dormito.security import password_hash


def test_argon2_uses_a_different_salt_for_each_hash(password: str) -> None:
    first = password_hash.hash(password)
    second = password_hash.hash(password)
    assert first.startswith("$argon2id$")
    assert first != second
    assert password_hash.verify(password, first)
    assert password_hash.verify(password, second)
    assert not password_hash.verify(password + "wrong", first)
