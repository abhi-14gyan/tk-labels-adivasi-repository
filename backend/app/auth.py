import os
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from .db import get_db
from .models import User
from .policy import Subject

SECRET = os.environ.get("TK_SECRET", "dev-only-secret-change-me-please-0123456789")
ALGO = "HS256"


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=6)).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


def create_token(user: User) -> str:
    payload = {"sub": str(user.id), "exp": datetime.now(timezone.utc) + timedelta(hours=12)}
    return jwt.encode(payload, SECRET, algorithm=ALGO)


def optional_user(authorization: str | None = Header(default=None),
                  db: Session = Depends(get_db)) -> User | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    try:
        data = jwt.decode(authorization.split(" ", 1)[1], SECRET, algorithms=[ALGO])
    except jwt.PyJWTError:
        return None
    return db.get(User, int(data["sub"]))


def require_user(user: User | None = Depends(optional_user)) -> User:
    if user is None:
        raise HTTPException(401, "Please log in")
    return user


def require_steward(user: User = Depends(require_user)) -> User:
    if user.role not in ("steward", "admin"):
        raise HTTPException(403, "Only community stewards can do this")
    return user


def subject_for(user: User | None) -> Subject:
    if user is None:
        return Subject()
    return Subject(role=user.role, user_id=user.id, community_id=user.community_id,
                   gender=user.gender, initiated=user.initiated)
