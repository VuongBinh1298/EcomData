"""Password hashing (scrypt), DB-backed sessions, role guards, secret encryption."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException, Request
from sqlalchemy import delete

from app.config import settings
from app.db import SessionLocal
from app.models import User, UserSession

COOKIE = "sa_session"
ROLES = ("admin", "seller")


# ---- passwords -----------------------------------------------------------------
def hash_password(pw: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${dk.hex()}"


def verify_password(pw: str, stored: str) -> bool:
    try:
        _, salt, dk = stored.split("$")
    except ValueError:
        return False
    got = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1, dklen=32)
    return hmac.compare_digest(got.hex(), dk)


def validate_password(pw: str) -> None:
    if len(pw) < 8 or pw.isdigit() or pw.isalpha():
        raise HTTPException(400, "Mật khẩu cần ≥ 8 ký tự, gồm cả chữ và số")


# ---- login throttling (per IP + username) --------------------------------------
_fails: dict[str, list[float]] = defaultdict(list)
MAX_FAILS, WINDOW = 5, 300


def check_throttle(key: str) -> None:
    now = time.time()
    _fails[key] = [t for t in _fails[key] if now - t < WINDOW]
    if len(_fails[key]) >= MAX_FAILS:
        raise HTTPException(429, "Đăng nhập sai quá nhiều lần, thử lại sau 5 phút")


def record_fail(key: str) -> None:
    _fails[key].append(time.time())


# ---- sessions --------------------------------------------------------------------
def _h(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    async with SessionLocal() as s:
        now = datetime.now(timezone.utc)
        await s.execute(delete(UserSession).where(UserSession.expires_at < now))
        s.add(UserSession(token_hash=_h(token), user_id=user_id,
                          expires_at=now + timedelta(days=settings.session_days)))
        await s.commit()
    return token


async def drop_session(token: str | None, user_id: int | None = None) -> None:
    async with SessionLocal() as s:
        if user_id is not None:
            await s.execute(delete(UserSession).where(UserSession.user_id == user_id))
        elif token:
            await s.execute(delete(UserSession).where(UserSession.token_hash == _h(token)))
        await s.commit()


async def current_user(request: Request) -> User:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Chưa đăng nhập")
    async with SessionLocal() as s:
        sess = await s.get(UserSession, _h(token))
        if not sess or sess.expires_at < datetime.now(timezone.utc):
            raise HTTPException(401, "Phiên đăng nhập đã hết hạn")
        user = await s.get(User, sess.user_id)
    if not user or not user.active:
        raise HTTPException(401, "Tài khoản đã bị khoá")
    return user


async def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Chỉ admin được truy cập")
    return user


# ---- secret encryption -------------------------------------------------------------
def _fernet() -> Fernet:
    if not settings.app_secret_key:
        raise RuntimeError("APP_SECRET_KEY chưa được đặt trong .env")
    key = hashlib.sha256(settings.app_secret_key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken:
        return ""
