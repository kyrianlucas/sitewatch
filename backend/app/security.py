"""Password scrambling and login tokens."""

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()

# Compared against when a username is unknown, so a wrong username takes as long
# to reject as a wrong password. Otherwise timing would reveal who has an account.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe())


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        matches = _hasher.verify(password_hash or _DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return matches and password_hash is not None


def new_token() -> str:
    """A long random value that nobody could guess."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Store only this, so a leaked database cannot be used to log in."""
    return hashlib.sha256(token.encode()).hexdigest()
