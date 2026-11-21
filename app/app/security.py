"""Password hashing (PBKDF2-SHA256, stdlib) and role checks."""
import hashlib
import hmac
import os

from fastapi import Request, HTTPException, Depends
from sqlalchemy.orm import Session

from .database import get_db
from .models import User, AGENT, ADMIN

_ITERATIONS = 310_000


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITERATIONS)
    return f"pbkdf2_sha256${_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt_hex, digest_hex = stored.split("$")
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations))
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


class LoginRequired(Exception):
    """Raised when a page needs a logged-in user; handled by redirecting to /login."""


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id else None
    if not user:
        raise LoginRequired()
    return user


def is_staff(user: User) -> bool:
    return user.role in (AGENT, ADMIN)


def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != ADMIN:
        raise HTTPException(status_code=403, detail="Admins only")
    return user
