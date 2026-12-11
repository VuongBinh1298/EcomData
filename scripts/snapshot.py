"""Dump read-only JSON snapshots of every GET view the UI uses, for the static build (frontend VITE_STATIC=1).
Runs the API in-process with an auth override (no user/session created). Never dumps /admin or /auth routes.
Usage: cd backend && uv run python ../scripts/snapshot.py <out_dir>"""
import asyncio
import calendar
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import httpx

from app import runtime_config
from app.analytics import service
from app.main import app
from app.security import current_user


class _U:
    id, username, full_name, role, active = 0, "snapshot", "snapshot", "seller", True


def key(p: str) -> str:
    return re.sub(r"[^A-Za-z0-9-]+", "_", p.lstrip("/"))


def presets(t: date) -> dict[str, tuple[date, date]]:
    last = lambda n: (t - timedelta(days=n - 1), t)
    pm_end = t.replace(day=1) - timedelta(days=1)
    return {"7": last(7), "30": last(30), "60": last(60), "90": last(90), "180": last(180),
            "month": (t.replace(day=1), t), "prevMonth": (pm_end.replace(day=1), pm_end), "year": (t.replace(month=1, day=1), t)}


async def main(out: Path) -> None:
    await runtime_config.load_overrides()
    app.dependency_overrides[current_user] = lambda: _U()
    t = service.today()
    rngs = presets(t)
    paths = ["/status", "/health-check/months", "/health-check", "/cashflow", "/strategy/sources", "/costs", "/ads"]
    for s, e in rngs.values():
        q = f"start={s}&end={e}"
        paths += [f"/overview?{q}", f"/products?{q}", f"/cashflow?{q}", f"/customers/rfm?{q}", f"/insights?{q}", f"/strategy?{q}"]
        paths += [f"/pnl?{q}&period={p}" for p in ("day", "week", "month")]
        paths += [f"/forecast?horizon={h}&start={s}" for h in (14, 30, 60)]
    out.mkdir(parents=True, exist_ok=True)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://x", timeout=120) as c:
        months = (await c.get("/api/health-check/months")).json()
        paths += [f"/health-check?month={m}" for m in months]
        for p in dict.fromkeys(paths):
            r = await c.get("/api" + p)
            if r.status_code != 200:
                print("skip", p, r.status_code); continue
            (out / f"{key(p)}.json").write_bytes(r.content)
    print(len(list(out.glob('*.json'))), "files, snapshot date", t)
    (out.parent / "snap_date.txt").write_text(str(t))

asyncio.run(main(Path(sys.argv[1]).resolve()))
