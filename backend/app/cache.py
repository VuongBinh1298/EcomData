"""Redis JSON cache keyed by data version (bumped after each sync). Degrades to no-cache."""
import json

import orjson
import logging
from collections.abc import Awaitable, Callable

import redis.asyncio as aioredis

from app.config import settings

log = logging.getLogger(__name__)
_r = aioredis.from_url(settings.redis_url, decode_responses=True)
VERSION_KEY = "sa:data_version"


async def data_version() -> str:
    try:
        return await _r.get(VERSION_KEY) or "0"
    except Exception:
        return "nocache"


async def bump_version() -> None:
    try:
        await _r.incr(VERSION_KEY)
    except Exception as e:
        log.warning("redis unavailable: %s", e)


async def cached(key: str, compute: Callable[[], Awaitable], ttl: int = 3600):
    ver = await data_version()
    if ver == "nocache":
        return await compute()
    full = f"sa:{ver}:{key}"
    try:
        hit = await _r.get(full)
        if hit:
            return json.loads(hit)
    except Exception:
        return await compute()
    value = await compute()
    try:
        await _r.set(full, orjson.dumps(value, option=orjson.OPT_NON_STR_KEYS), ex=ttl)
    except Exception:
        pass
    return value


async def ping() -> bool:
    try:
        return bool(await _r.ping())
    except Exception:
        return False
