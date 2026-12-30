from app.core.security import create_token, hash_password, read_token, verify_password

SECRET = "x" * 40


def test_password_round_trip():
    stored = hash_password("correct horse battery")
    assert verify_password("correct horse battery", stored)
    assert not verify_password("wrong password", stored)
    assert stored != hash_password("correct horse battery")


def test_malformed_hash_is_rejected():
    assert not verify_password("anything", "not-a-hash")


def test_token_round_trip_expiry_and_tampering():
    assert read_token(create_token("abc", SECRET, 5), SECRET) == "abc"
    assert read_token(create_token("abc", SECRET, -1), SECRET) is None
    assert read_token(create_token("abc", SECRET, 5), "y" * 40) is None
