"""Password, TOTP, PIN and token helpers (T-SEC-1, T-ROLE-5)."""
import hashlib
import hmac
import secrets
import time
from functools import lru_cache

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
    return totp_step(secret, code) is not None


def totp_step(secret: str | None, code: str | None, now: float | None = None) -> int | None:
    """The 30-second step the code belongs to (now, or one step either side), or None. Callers that must not accept
    the same code twice record the step (VAPT F4)."""
    if not secret or not code or not code.isdigit():
        return None
    t = pyotp.TOTP(secret)
    cur = int((now if now is not None else time.time()) // t.interval)
    for step in (cur, cur - 1, cur + 1):
        if hmac.compare_digest(t.generate_otp(step), code):
            return step
    return None


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    return _ph.hash(secrets.token_urlsafe(16))


def burn_time_like_a_password_check(value: str) -> None:
    """For a username that doesn't exist: do the same work as a real check, so the answer takes as long (VAPT F4)."""
    verify_secret(_dummy_hash(), value)


def valid_pin(pin: str) -> bool:
    return len(pin) == 6 and pin.isdigit()


def new_token() -> tuple[str, str]:
    """Returns (token for the client, hash to store)."""
    token = secrets.token_urlsafe(32)
    return token, token_hash(token)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
