"""Password, TOTP, PIN and token helpers (T-SEC-1, T-ROLE-5)."""
import hashlib
import secrets

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError

_ph = PasswordHasher()


def hash_secret(value: str) -> str:
    return _ph.hash(value)


def verify_secret(hashed: str | None, value: str) -> bool:
    if not hashed:
        return False
    try:
        return _ph.verify(hashed, value)
    except (VerifyMismatchError, VerificationError):
        return False


def new_totp_secret() -> str:
    return pyotp.random_base32()


def verify_totp(secret: str | None, code: str) -> bool:
    return bool(secret) and pyotp.TOTP(secret).verify(code, valid_window=1)


def valid_pin(pin: str) -> bool:
    return len(pin) == 6 and pin.isdigit()


def new_token() -> tuple[str, str]:
    """Returns (token for the client, hash to store)."""
    token = secrets.token_urlsafe(32)
    return token, token_hash(token)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
