from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.models import User
from app.security import (COOKIE, check_throttle, create_session, current_user, drop_session, hash_password,
                          record_fail, validate_password, verify_password)

router = APIRouter(prefix="/api/auth")


class LoginIn(BaseModel):
    username: str
    password: str


def public(u: User) -> dict:
    return {"id": u.id, "username": u.username, "full_name": u.full_name, "role": u.role}


@router.post("/login")
async def login(body: LoginIn, request: Request, response: Response):
    uname = body.username.strip().lower()
    key = f"{request.client.host if request.client else '?'}:{uname}"
    check_throttle(key)
    async with SessionLocal() as s:
        user = await s.scalar(select(User).where(User.username == uname))
        if not user or not user.active or not verify_password(body.password, user.password_hash):
            record_fail(key)
            raise HTTPException(401, "Sai tên đăng nhập hoặc mật khẩu")
        user.last_login = datetime.now(timezone.utc)
        await s.commit()
    token = await create_session(user.id)
    response.set_cookie(COOKIE, token, httponly=True, samesite="lax", max_age=settings.session_days * 86400, path="/")
    return public(user)


@router.post("/logout")
async def logout(request: Request, response: Response):
    await drop_session(request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
async def me(user: User = Depends(current_user)):
    return public(user)


class PasswordIn(BaseModel):
    current_password: str
    new_password: str


@router.post("/change-password")
async def change_password(body: PasswordIn, request: Request, response: Response, user: User = Depends(current_user)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Mật khẩu hiện tại không đúng")
    validate_password(body.new_password)
    async with SessionLocal() as s:
        u = await s.get(User, user.id)
        u.password_hash = hash_password(body.new_password)
        await s.commit()
    await drop_session(None, user_id=user.id)  # sign out everywhere, then re-issue this session
    response.set_cookie(COOKIE, await create_session(user.id), httponly=True, samesite="lax",
                        max_age=settings.session_days * 86400, path="/")
    return {"ok": True}
