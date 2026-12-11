"""Health check: actual performance vs the monthly target plan (Masterfile) + KPI thresholds."""
from __future__ import annotations

import calendar
import re
import unicodedata
from datetime import date, timedelta

import polars as pl

from app.analytics.core import _kpis, _r, _window

PLATFORM_LABEL = {"tiktok": "TikTok Shop", "shopee": "Shopee", "lazada": "Lazada"}


def _d(s: str) -> date:
    return date.fromisoformat(s)


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFC", (s or "").lower())
    return re.sub(r"\s+", " ", s).strip()


def status_of(ratio: float | None, good: float, warn: float, higher_is_better: bool = True) -> str:
    if ratio is None:
        return "na"
    if higher_is_better:
        return "good" if ratio >= good else "warn" if ratio >= warn else "bad"
    return "good" if ratio <= good else "warn" if ratio <= warn else "bad"


def _pace(label: str, target_month: float, target_cum: float, actual: float, elapsed: int, remaining: int,
          days_in_month: int, good: float, warn: float) -> dict:
    pct_cum = actual / target_cum if target_cum else None
    remain = max(target_month - actual, 0)
    proj = actual / elapsed * days_in_month if elapsed else 0
    return {
        "label": label, "target_month": _r(target_month), "target_to_date": _r(target_cum), "actual": _r(actual),
        "gap": _r(actual - target_cum), "pct_to_date": _r(pct_cum, 4) if pct_cum is not None else None,
        "pct_month": _r(actual / target_month, 4) if target_month else None,
        "remaining": _r(remain), "need_per_day": _r(remain / remaining) if remaining else 0,
        "projected": _r(proj), "projected_pct": _r(proj / target_month, 4) if target_month else None,
        "status": status_of(pct_cum, good, warn),
    }


def health_check(f: pl.DataFrame, plan: dict, today: date, ads: pl.DataFrame | None, th: dict) -> dict:
    y, m = map(int, plan["month"].split("-"))
    days_in_month = calendar.monthrange(y, m)[1]
    m_start, m_end = date(y, m, 1), date(y, m, days_in_month)
    asof = min(today - timedelta(days=1), m_end)  # only complete days, like the Masterfile
    elapsed = max((asof - m_start).days + 1, 0)
    remaining = (m_end - asof).days if elapsed else days_in_month
    good, warn = th["pace_good_pct"] / 100, th["pace_warn_pct"] / 100

    # daily targets from weekly plan (even split inside each week, as in the sheet with coefficient 1.0)
    tgt_gmv: dict[date, float] = {}
    tgt_orders: dict[date, float] = {}
    for w in plan["weeks"]:
        s, e = _d(w["start"]), _d(w["end"])
        n = (e - s).days + 1
        for i in range(n):
            tgt_gmv[s + timedelta(days=i)] = w["gmv"] / n
            tgt_orders[s + timedelta(days=i)] = w.get("orders", 0) / n
    total = plan["target_gmv"] or 1
    share = {p: c["gmv"] / total for p, c in plan.get("channels", {}).items()}

    cur = _window(f, m_start, asof) if elapsed else f.clear()
    k = _kpis(cur)
    target_cum = sum(v for d, v in tgt_gmv.items() if d <= asof)
    orders_target_cum = sum(v for d, v in tgt_orders.items() if d <= asof)

    overall = _pace("Tổng", plan["target_gmv"], target_cum, k["gmv"], elapsed, remaining, days_in_month, good, warn)

    channels = []
    for p, c in plan.get("channels", {}).items():
        a = _kpis(cur.filter(pl.col("platform") == p))["gmv"] if not cur.is_empty() else 0
        row = _pace(PLATFORM_LABEL.get(p, p), c["gmv"], target_cum * share[p], a, elapsed, remaining,
                    days_in_month, good, warn)
        row["platform"] = p
        row["sources"] = c.get("sources", {})
        channels.append(row)

    weeks = []
    for w in plan["weeks"]:
        s, e = _d(w["start"]), _d(w["end"])
        upto = min(e, asof)
        t_to_date = sum(v for d, v in tgt_gmv.items() if s <= d <= upto) if upto >= s else 0
        a = _kpis(_window(f, s, upto))["gmv"] if upto >= s else None
        pct = (a / t_to_date) if a is not None and t_to_date else None
        weeks.append({"label": w["label"], "start": s, "end": e, "target": w["gmv"], "target_to_date": _r(t_to_date),
                      "actual": _r(a) if a is not None else None, "pct_to_date": _r(pct, 4) if pct is not None else None,
                      "status": status_of(pct, good, warn) if pct is not None else "na",
                      "state": "done" if today > e else "running" if today >= s else "future"})

    # daily series for the pacing chart
    by_day = dict(cur.group_by("day").agg(pl.col("gmv").sum()).iter_rows()) if not cur.is_empty() else {}
    series, ct, ca = [], 0.0, 0.0
    for i in range(days_in_month):
        d = m_start + timedelta(days=i)
        ct += tgt_gmv.get(d, 0)
        row = {"day": d, "target": _r(tgt_gmv.get(d, 0)), "cum_target": _r(ct)}
        if d <= asof:
            ca += by_day.get(d, 0.0)
            row |= {"actual": _r(by_day.get(d, 0.0)), "cum_actual": _r(ca)}
        series.append(row)

    # KPI health vs base
    spend = 0.0
    if ads is not None and not ads.is_empty() and elapsed:
        spend = float(ads.filter(pl.col("day").is_between(m_start, asof))["amount"].sum() or 0)
    net_profit = (k["profit"] or 0) - spend
    net_margin = net_profit / k["net_revenue"] if k["net_revenue"] else None
    roas = k["gmv"] / spend if spend else None
    aov_t = plan.get("target_aov") or 0
    metrics = [
        {"key": "aov", "label": "AOV (giá trị đơn TB)", "actual": k["aov"], "base": aov_t, "fmt": "vnd",
         "status": status_of(k["aov"] / aov_t if aov_t else None, 1.0, 0.9),
         "hint": "Thấp hơn kế hoạch → đẩy combo/upsell, ngưỡng freeship"},
        {"key": "orders", "label": "Số đơn (luỹ kế)", "actual": k["orders"], "base": _r(orders_target_cum), "fmt": "num",
         "status": status_of(k["orders"] / orders_target_cum if orders_target_cum else None, good, warn),
         "hint": f"Kế hoạch tháng {plan.get('target_orders', 0):,} đơn".replace(",", ".")},
        {"key": "cancel_rate", "label": "Tỷ lệ huỷ", "actual": k["cancel_rate"], "base": th["max_cancel_pct"] / 100,
         "fmt": "pct", "status": status_of(k["cancel_rate"], th["max_cancel_pct"] / 100, th["max_cancel_pct"] / 100 * 1.5, False),
         "hint": "Cao → kiểm tra tồn kho, thời gian xử lý đơn, COD"},
        {"key": "return_rate", "label": "Tỷ lệ hoàn", "actual": k["return_rate"], "base": th["high_return_pct"] / 100,
         "fmt": "pct", "status": status_of(k["return_rate"], th["high_return_pct"] / 100, th["high_return_pct"] / 100 * 1.5, False),
         "hint": "Cao → kiểm tra mô tả, đóng gói, chất lượng"},
        {"key": "net_margin", "label": "Biên lợi nhuận ròng (sau ads)", "actual": _r(net_margin, 4) if net_margin is not None else None,
         "base": th["min_net_margin_pct"] / 100, "fmt": "pct",
         "status": status_of(net_margin, th["min_net_margin_pct"] / 100, th["min_net_margin_pct"] / 200),
         "hint": "Thấp → rà soát giá vốn, voucher, chi phí ads"},
        {"key": "roas", "label": "ROAS (GMV / chi phí ads)", "actual": _r(roas, 2) if roas is not None else None,
         "base": th["min_roas"], "fmt": "x", "status": status_of(roas / th["min_roas"] if roas else None, 1.0, 0.75),
         "hint": "Chưa nhập chi phí ads" if roas is None else "Thấp → tắt chiến dịch ROI kém, dồn ngân sách"},
    ]

    # SKU targets (match by sku code, else by normalized product name)
    skus = []
    if plan.get("skus"):
        names = cur.group_by("sku").agg(pl.col("product_name").first(), pl.col("gmv").sum()) if not cur.is_empty() else None
        by_sku = {r["sku"]: r["gmv"] for r in names.to_dicts()} if names is not None else {}
        by_name = {_norm(r["product_name"]): r["gmv"] for r in names.to_dicts()} if names is not None else {}
        for s in plan["skus"]:
            t_to_date = 0.0
            for w, wt in zip(plan["weeks"], s["weeks"]):
                ws, we = _d(w["start"]), _d(w["end"])
                n = (we - ws).days + 1
                done = max(0, min((asof - ws).days + 1, n))
                t_to_date += wt * done / n
            actual = by_sku.get(s.get("sku") or "") if s.get("sku") else None
            if actual is None:
                actual = by_name.get(_norm(s["name"]))
            pct = actual / t_to_date if actual is not None and t_to_date else None
            skus.append({"name": s["name"], "group": s.get("group", ""), "target_month": sum(s["weeks"]),
                         "target_to_date": _r(t_to_date), "actual": _r(actual) if actual is not None else None,
                         "pct_to_date": _r(pct, 4) if pct is not None else None,
                         "status": status_of(pct, good, warn) if actual is not None else "na",
                         "matched": actual is not None})
        skus.sort(key=lambda r: -r["target_month"])

    scored = [x["status"] for x in [overall, *channels, *metrics] if x["status"] != "na"]
    score = round(100 * sum({"good": 1, "warn": 0.5, "bad": 0}[s] for s in scored) / len(scored)) if scored else None
    return {
        "month": plan["month"], "plan_name": plan.get("name", ""), "asof": asof if elapsed else None,
        "days_elapsed": elapsed, "days_remaining": remaining, "days_in_month": days_in_month,
        "score": score, "overall": overall, "channels": channels, "weeks": weeks, "metrics": metrics,
        "series": series, "skus": skus, "sku_matched": sum(1 for s in skus if s["matched"]),
        "thresholds": {"good": good, "warn": warn},
    }
