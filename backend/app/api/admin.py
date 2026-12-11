"""Admin-only API: runtime settings & API keys, user management (seller only), target plans, sync."""
import json
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import BaseModel, Field as PField
from sqlalchemy import func, select

from app import runtime_config
from app.cache import bump_version
from app.connectors import registry
from app.db import SessionLocal
from app.models import MarketSignal, SyncLog, TargetPlan, User
from app.scheduler import reschedule
from app.security import drop_session, hash_password, require_admin, validate_password
from app.sync import run_pipeline

router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)])


# ---- settings / API keys ----
@router.get("/settings")
async def get_settings():
    return runtime_config.public_view()


@router.put("/settings")
async def put_settings(values: dict, admin: User = Depends(require_admin)):
    try:
        changed = await runtime_config.save(values, admin.username)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if "sync_interval_min" in changed:
        reschedule()
    if any(k.endswith("_source") or k.startswith("tiktok_ads") for k in changed):
        registry.reset()
    await bump_version()
    return {"changed": changed}


# ---- users (admin can only create/manage sellers) ----
class UserIn(BaseModel):
    username: str = PField(min_length=3, max_length=64)
    full_name: str = ""
    password: str


class UserPatch(BaseModel):
    full_name: str | None = None
    active: bool | None = None
    password: str | None = None


def _pub(u: User) -> dict:
    return {"id": u.id, "username": u.username, "full_name": u.full_name, "role": u.role, "active": u.active,
            "created_at": u.created_at, "last_login": u.last_login}


@router.get("/users")
async def list_users():
    async with SessionLocal() as s:
        return [_pub(u) for u in (await s.scalars(select(User).order_by(User.role, User.username))).all()]


@router.post("/users")
async def create_user(body: UserIn):
    uname = body.username.strip().lower()
    if not re.fullmatch(r"[a-z0-9._-]{3,64}", uname):
        raise HTTPException(400, "Tên đăng nhập chỉ gồm a-z, 0-9, dấu . _ -")
    validate_password(body.password)
    async with SessionLocal() as s:
        if await s.scalar(select(func.count()).select_from(User).where(User.username == uname)):
            raise HTTPException(409, "Tên đăng nhập đã tồn tại")
        u = User(username=uname, full_name=body.full_name.strip(), password_hash=hash_password(body.password),
                 role="seller", active=True, created_at=datetime.now(timezone.utc))  # role is never user-supplied
        s.add(u)
        await s.commit()
        return _pub(u)


async def _seller(s, user_id: int) -> User:
    u = await s.get(User, user_id)
    if not u:
        raise HTTPException(404, "Không tìm thấy user")
    if u.role == "admin":
        raise HTTPException(403, "Không thể sửa/xoá tài khoản admin từ đây (admin tự đổi mật khẩu ở trang Tài khoản)")
    return u


@router.patch("/users/{user_id}")
async def update_user(user_id: int, body: UserPatch):
    async with SessionLocal() as s:
        u = await _seller(s, user_id)
        if body.full_name is not None:
            u.full_name = body.full_name.strip()
        if body.password:
            validate_password(body.password)
            u.password_hash = hash_password(body.password)
        if body.active is not None:
            u.active = body.active
        await s.commit()
        out = _pub(u)
    if body.password or body.active is False:
        await drop_session(None, user_id=user_id)
    return out


@router.delete("/users/{user_id}")
async def delete_user(user_id: int):
    async with SessionLocal() as s:
        u = await _seller(s, user_id)
        await s.delete(u)
        await s.commit()
    await drop_session(None, user_id=user_id)
    return {"ok": True}


# ---- target plans (health check base) ----
def _validate_plan(p: dict) -> dict:
    try:
        assert re.fullmatch(r"\d{4}-\d{2}", p["month"])
        p["target_gmv"] = float(p["target_gmv"])
        for w in p["weeks"]:
            datetime.fromisoformat(w["start"]), datetime.fromisoformat(w["end"])
            w["gmv"] = float(w["gmv"])
        for c in p.get("channels", {}).values():
            c["gmv"] = float(c["gmv"])
        for s in p.get("skus", []):
            assert s["name"] and len(s["weeks"]) == len(p["weeks"])
    except (KeyError, AssertionError, ValueError, TypeError) as e:
        raise HTTPException(400, f"Kế hoạch không hợp lệ: {e!r}")
    return p


@router.get("/targets/{month}")
async def get_target(month: str):
    async with SessionLocal() as s:
        t = await s.get(TargetPlan, month)
    if not t:
        raise HTTPException(404, "Chưa có kế hoạch")
    return t.data


async def _store_plan(plan: dict):
    plan = _validate_plan(plan)
    async with SessionLocal() as s:
        t = await s.get(TargetPlan, plan["month"]) or TargetPlan(month=plan["month"])
        t.data, t.updated_at = plan, datetime.now(timezone.utc)
        s.add(t)
        await s.commit()
    await bump_version()
    return {"month": plan["month"], "weeks": len(plan["weeks"]), "skus": len(plan.get("skus", []))}


@router.put("/targets")
async def put_target(plan: dict):
    return await _store_plan(plan)


@router.post("/targets/upload")
async def upload_target(file: UploadFile):
    try:
        plan = json.loads((await file.read()).decode("utf-8-sig"))
    except json.JSONDecodeError as e:
        raise HTTPException(400, f"File JSON lỗi: {e}")
    return await _store_plan(plan)


# ---- market signals (benchmarks, calendar, trends) ----
@router.get("/market-signals/{key}")
async def get_signal(key: str):
    async with SessionLocal() as s:
        m = await s.get(MarketSignal, key)
    if not m:
        raise HTTPException(404, "Không có")
    return {"key": m.key, "data": m.data, "source": m.source, "fetched_at": m.fetched_at}


class SignalIn(BaseModel):
    data: dict
    source: str = "admin"


@router.put("/market-signals/{key}")
async def put_signal(key: str, body: SignalIn):
    if not re.fullmatch(r"[a-z0-9_]{3,64}", key):
        raise HTTPException(400, "key không hợp lệ")
    async with SessionLocal() as s:
        m = await s.get(MarketSignal, key) or MarketSignal(key=key)
        m.data, m.source, m.fetched_at = body.data, body.source, datetime.now(timezone.utc)
        s.add(m)
        await s.commit()
    await bump_version()
    return {"ok": True}


@router.post("/gmvmax/sync")
async def gmvmax_sync():
    """Kéo video GMV Max theo ngày ngay (cùng logic job 07:00)."""
    from app.connectors import tiktok_ads

    try:
        r = await tiktok_ads.run_gmvmax_daily()
    except Exception as e:
        raise HTTPException(502, f"{type(e).__name__}: {e}")
    await bump_version()
    return r


@router.post("/tiktok-ads/sync")
async def tiktok_ads_sync():
    from app.connectors import tiktok_ads

    try:
        r = await tiktok_ads.sync(force=True)
    except Exception as e:
        raise HTTPException(502, f"{type(e).__name__}: {e}")
    await bump_version()
    return r


# ---- sync ----
@router.post("/sync/run")
async def sync_now():
    return await run_pipeline()


@router.get("/sync/logs")
async def sync_logs(limit: int = 30):
    async with SessionLocal() as s:
        rows = (await s.scalars(select(SyncLog).order_by(SyncLog.id.desc()).limit(limit))).all()
    return [{c.name: getattr(r, c.name) for c in SyncLog.__table__.columns} for r in rows]
