from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .models import User, UserSession, utcnow
from .security import token_hash

COOKIE = "pb_session"


def client_ip(request: Request) -> str:
    # Caddy (our HTTPS proxy) sets X-Forwarded-For; trust only its first hop.
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Not logged in")
    s = db.scalar(select(UserSession).where(UserSession.token_hash == token_hash(token)))
    now = utcnow()
    if s is None or s.expires_at < now:
        raise HTTPException(401, "Session expired")
    if (now - s.last_seen_at).total_seconds() > 300:
        s.last_seen_at = now
        db.commit()
    user = db.get(User, s.user_id)
    if user is None:
        raise HTTPException(401, "Not logged in")
    return user
