"""Password hashing and login tokens."""

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

# Argon2id with the library's defaults (RFC 9106's low-memory profile): slow and
# memory-hungry on purpose, so guessing passwords from a stolen hash is expensive.
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    """True when the hash was made with older settings than the current ones."""
    return _hasher.check_needs_rehash(password_hash)


# Checked against when the username doesn't exist, so a wrong username takes as
# long as a wrong password and the response time doesn't reveal which usernames exist.
DUMMY_HASH = hash_password("not a real password")


def new_token() -> str:
    """256 random bits, safe to put in a cookie."""
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    # A plain fast hash is enough here: the token is random, not a guessable password.
    return hashlib.sha256(token.encode()).hexdigest()
