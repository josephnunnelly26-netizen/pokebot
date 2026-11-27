"""Passwords, sessions, encryption of stored secrets, log redaction and rate limiting."""
import hashlib
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import timedelta

import bcrypt
from cryptography.fernet import Fernet, InvalidToken

from .config import get_settings

# ---------- passwords ----------

def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode()[:72], bcrypt.gensalt(rounds=12)).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode()[:72], hashed.encode())
    except ValueError:
        return False


def password_problems(pw: str) -> str | None:
    if len(pw) < 12:
        return "Password must be at least 12 characters."
    return None


# ---------- session tokens (only a hash is stored in the DB) ----------

def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def session_lifetime() -> timedelta:
    return timedelta(hours=get_settings().session_hours)


# ---------- encryption of sensitive settings ----------
_fernet: Fernet | None = None


def fernet() -> Fernet:
    global _fernet
    if _fernet is None:
        key = get_settings().encryption_key
        if not key:
            raise RuntimeError(
                "ENCRYPTION_KEY is not set. Run scripts/install.sh or see docs/SETUP.md to generate one."
            )
        _fernet = Fernet(key.encode())
    return _fernet


ENC_PREFIX = "enc:"


def encrypt(value: str) -> str:
    if not value:
        return ""
    return ENC_PREFIX + fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    if not value:
        return ""
    if not value.startswith(ENC_PREFIX):
        return value
    try:
        return fernet().decrypt(value[len(ENC_PREFIX):].encode()).decode()
    except InvalidToken:
        return ""


def mask(value: str) -> str:
    """What the dashboard shows for a saved secret."""
    plain = decrypt(value)
    if not plain:
        return ""
    return "••••••" + plain[-4:] if len(plain) > 8 else "••••••"


def is_masked(value: str | None) -> bool:
    return bool(value) and value.startswith("••••••")


# ---------- redaction: keep secrets and card numbers out of logs/notifications ----------
_CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
_SECRET_QS = re.compile(r"(?i)(api[_-]?key|apikey|token|secret|password|signature)=([^&\s]+)")
_DISCORD = re.compile(r"(https://(?:\w+\.)?discord(?:app)?\.com/api/webhooks/\d+/)[\w-]+")
_TG = re.compile(r"(api\.telegram\.org/bot)[\w:-]+")


def redact(text: str) -> str:
    if not text:
        return text
    text = _CARD.sub("[redacted-number]", text)
    text = _SECRET_QS.sub(r"\1=[redacted]", text)
    text = _DISCORD.sub(r"\1[redacted]", text)
    text = _TG.sub(r"\1[redacted]", text)
    return text


# ---------- simple in-memory rate limiter ----------
class RateLimiter:
    def __init__(self, limit: int, window_seconds: float):
        self.limit = limit
        self.window = window_seconds
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def hit(self, key: str) -> bool:
        """Record a hit. Returns False if the key is over the limit."""
        now = time.monotonic()
        with self.lock:
            q = self.hits[key]
            while q and now - q[0] > self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True

    def reset(self, key: str):
        with self.lock:
            self.hits.pop(key, None)


login_limiter = RateLimiter(limit=5, window_seconds=15 * 60)  # 5 failed logins per 15 minutes per IP
api_limiter = RateLimiter(limit=300, window_seconds=60)  # 300 requests/minute per IP
