"""GETMAN offline password security candidate."""

from passlib.context import CryptContext


_password_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
    bcrypt__rounds=12,
)

MAX_PASSWORD_BYTES = 72
MIN_NEW_PASSWORD_LENGTH = 8


def _validate_password(password: str) -> None:
    if not isinstance(password, str):
        raise ValueError("Invalid password")

    if not password or "\x00" in password:
        raise ValueError("Invalid password")

    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise ValueError("Password exceeds bcrypt byte limit")


def validate_new_password(password: str) -> None:
    _validate_password(password)
    if len(password) < MIN_NEW_PASSWORD_LENGTH:
        raise ValueError("Password must contain at least 8 characters")


def hash_password(password: str) -> str:
    validate_new_password(password)
    return _password_context.hash(password)


def verify_password(password: str, encoded_hash: str) -> bool:
    if not isinstance(encoded_hash, str) or not encoded_hash:
        return False

    try:
        _validate_password(password)
        return _password_context.verify(password, encoded_hash)
    except (ValueError, TypeError):
        return False
