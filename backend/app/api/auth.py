from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import COOKIE, client_ip, current_user
from ..models import User, UserSession, utcnow
from ..security import (
    hash_password, login_limiter, new_token, password_problems, session_lifetime, token_hash, verify_password,
)
from ..services.logs import activity

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginIn(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    if not login_limiter.hit(ip):
        raise HTTPException(429, "Too many login attempts. Wait 15 minutes and try again.")
    user = db.scalar(select(User).where(User.username == body.username.strip()))
    if user is None or not verify_password(body.password, user.password_hash):
        activity(db, f"Failed login for '{body.username[:40]}' from {ip}", "warning", "auth")
        db.commit()
        raise HTTPException(401, "Wrong username or password")
    login_limiter.reset(ip)
    token = new_token()
    now = utcnow()
    db.execute(delete(UserSession).where(UserSession.expires_at < now))
    db.add(UserSession(token_hash=token_hash(token), user_id=user.id, expires_at=now + session_lifetime(),
                       ip=ip, user_agent=request.headers.get("user-agent", "")[:300]))
    activity(db, f"Logged in from {ip}", "info", "auth")
    db.commit()
    s = get_settings()
    response.set_cookie(COOKIE, token, max_age=int(session_lifetime().total_seconds()), httponly=True,
                        secure=s.cookie_secure, samesite="strict", path="/")
    return {"ok": True, "username": user.username}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(COOKIE)
    if token:
        db.execute(delete(UserSession).where(UserSession.token_hash == token_hash(token)))
        db.commit()
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"username": user.username}


class PasswordIn(BaseModel):
    current_password: str
    new_password: str


@router.post("/change-password")
def change_password(body: PasswordIn, request: Request, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is wrong")
    problem = password_problems(body.new_password)
    if problem:
        raise HTTPException(400, problem)
    user.password_hash = hash_password(body.new_password)
    # log out every other device
    keep = token_hash(request.cookies.get(COOKIE, ""))
    db.execute(delete(UserSession).where(UserSession.user_id == user.id, UserSession.token_hash != keep))
    activity(db, "Password changed; other sessions logged out", "info", "auth")
    db.commit()
    return {"ok": True}


@router.post("/logout-everywhere")
def logout_all(user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    db.commit()
    return {"ok": True}


def ensure_admin(db: Session):
    """Create the admin account from ADMIN_USERNAME / ADMIN_PASSWORD on first start."""
    s = get_settings()
    if db.scalar(select(User.id).limit(1)):
        return
    if not s.admin_password:
        raise RuntimeError("ADMIN_PASSWORD is not set in .env")
    problem = password_problems(s.admin_password)
    if problem:
        raise RuntimeError(f"ADMIN_PASSWORD: {problem}")
    db.add(User(username=s.admin_username, password_hash=hash_password(s.admin_password)))
    db.commit()

