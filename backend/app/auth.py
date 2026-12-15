"""Authentication and authorization.

Tokens are JWTs. Browsers get them in an httpOnly cookie (so page scripts
can't read them); API clients may send ``Authorization: Bearer <token>``.

Roles are ordered: admin > researcher > instructor > student.
Instructors see class-level aggregates only (app/instructor.py). ``require_role("researcher")``
admits researchers and admins.

CSRF: when a state-changing request is authenticated by cookie, its ``Origin``
header (if any) must be one of ALLOWED_ORIGINS.
"""

from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordBearer
from jwt import InvalidTokenError
from sqlalchemy.orm import Session

from . import models
from .db import get_db
from .settings import settings

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = settings.ACCESS_TOKEN_EXPIRE_MINUTES

ROLES = ("student", "instructor", "researcher", "admin")
_ROLE_RANK = {r: i for i, r in enumerate(ROLES)}
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt(rounds=settings.BCRYPT_ROUNDS)).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(UTC) + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict:
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM])


def set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        settings.AUTH_COOKIE_NAME,
        token,
        max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.COOKIE_SAMESITE.lower(),  # type: ignore[arg-type]
        path="/",
    )


def clear_auth_cookie(response: Response) -> None:
    response.delete_cookie(
        settings.AUTH_COOKIE_NAME,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite=settings.COOKIE_SAMESITE.lower(),  # type: ignore[arg-type]
    )


def has_role(user: models.User, role: str) -> bool:
    return _ROLE_RANK.get(user.role, -1) >= _ROLE_RANK[role]


def _check_csrf_origin(request: Request) -> None:
    if request.method in _SAFE_METHODS:
        return
    origin = request.headers.get("origin")
    if origin and origin not in settings.allowed_origins_list:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-site request rejected")


def get_current_user(
    request: Request,
    bearer: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> models.User | None:
    token = bearer
    if token is None:
        token = request.cookies.get(settings.AUTH_COOKIE_NAME)
        if token is not None:
            _check_csrf_origin(request)
    if token is None:
        return None
    try:
        payload = decode_access_token(token)
    except InvalidTokenError:
        return None
    user_id = payload.get("sub")
    if not user_id:
        return None
    return db.get(models.User, user_id)


def require_user(user: models.User | None = Depends(get_current_user)) -> models.User:
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    return user


def require_role(role: str):
    """Dependency factory: the caller must have at least ``role``."""
    if role not in _ROLE_RANK:
        raise ValueError(f"unknown role {role!r}")

    def _dep(user: models.User = Depends(require_user)) -> models.User:
        if not has_role(user, role):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Requires {role} role")
        return user

    return _dep


require_instructor = require_role("instructor")
require_researcher = require_role("researcher")
require_admin = require_role("admin")


def get_owned_session(db: Session, session_id: str, user: models.User) -> models.Session:
    """Return the session if ``user`` owns it (admins may access any). 404 otherwise.

    Unknown and foreign sessions both answer 404 so session ids can't be probed.
    """
    s = db.get(models.Session, session_id)
    if s is None or (s.user_id != user.id and not has_role(user, "admin")):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return s
