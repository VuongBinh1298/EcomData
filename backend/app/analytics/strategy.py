"""Recommendation engine: turns sales, cost, ads, traffic, stock and market signals into ranked actions.

Methods (all standard, explainable; every output carries the numbers it was derived from):
  1. Unit economics — contribution margin before ads (CM), break-even ROAS = 1/CM, target ROAS = 1/(CM - target).
  2. Budget allocation — equi-marginal principle on a log response curve GMV_ads = a + b·ln(spend);
     marginal ROAS = b / spend. Scale where mROAS > target ROAS, cut where < break-even (±20–30%/week rule).
  3. Product portfolio — ABC (Pareto) × BCG × margin × stock cover → Scale / Fix price / Harvest / Cut,
     prioritised with ICE (Impact × Confidence × Ease).
  4. Channel attractiveness — GE-McKinsey-style 3×3: market growth & our CM (attractiveness) vs our growth & share (strength).
  5. Content mix — funnel by traffic source (impressions → visitors → buyers): CVR and GMV per 1,000 impressions.
  6. Customer economics — 12-month CLV (contribution) vs CAC, LTV:CAC ≥ 3 rule; RFM segments.
  7. Seasonality — weekday / double-day / payday uplift indices from own history → event calendar budget weights.
  8. Plan gap — remaining GMV vs run-rate → ads budget needed at marginal ROAS, profit check.
"""
from __future__ import annotations

import math
import re
import unicodedata
from datetime import date, timedelta

import polars as pl

from app.analytics.core import _kpis, _r, _window, prev_period

PF = {"tiktok": "TikTok Shop", "shopee": "Shopee", "lazada": "Lazada"}
SOURCE_LABEL = {"LIVE": "LIVE", "VIDEO": "Video", "PRODUCT_CARD": "Thẻ sản phẩm", "ALL": "Tất cả"}
LEAD_TIME_DAYS = 14
CATEGORY_TAGS = ("traicaysay", "traicay", "doanvat", "hatdinhduong", "eatclean", "healthy", "ankieng", "giamcan",
                 "quatet", "hopqua", "giotqua", "banhtet", "granola", "sayde", "saykho")
STOP = {"khong", "canh", "trang", "viet", "bien", "banh", "zipper", "combo", "sanwan", "size", "jumbo", "nhan", "xanh",
        "tong", "hop", "nho", "khac", "loai", "100g", "200g", "500g"}


def _ascii(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").lower().replace("đ", "d"))
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in s if unicodedata.category(c) != "Mn"))


def _vnd(x: float) -> str:
    a = abs(x)
    if a >= 1e9:
        return f"{x / 1e9:,.2f} tỷđ".replace(",", "X").replace(".", ",").replace("X", ".")
    if a >= 1e6:
        return f"{x / 1e6:,.1f} trđ".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{x:,.0f}đ".replace(",", ".")


def _pct(x: float | None, d: int = 0) -> str:
    return "–" if x is None else f"{x * 100:.{d}f}%"


# ------------------------------------------------------------------------------------------ 1+2 budget
def _response_curve(daily: pl.DataFrame) -> dict | None:
    """OLS of attributed GMV on ln(spend). Returns b and R² or None when not identifiable."""
    d = daily.filter((pl.col("amount") > 0) & pl.col("attributed_gmv").is_not_null())
    if d.height < 14:
        return None
    x = [math.log(v) for v in d["amount"].to_list()]
    y = d["attributed_gmv"].to_list()
    n, mx, my = len(x), sum(x) / len(x), sum(y) / len(y)
    sxx = sum((a - mx) ** 2 for a in x)
    if sxx < 0.05:  # spend barely varied → slope not identifiable
        return None
    b = sum((a - mx) * (c - my) for a, c in zip(x, y)) / sxx
    ss_tot = sum((c - my) ** 2 for c in y) or 1
    ss_res = sum((c - (my + b * (a - mx))) ** 2 for a, c in zip(x, y))
    return {"b": b, "r2": 1 - ss_res / ss_tot, "n": n}


def unit_economics_and_budget(f: pl.DataFrame, ads: pl.DataFrame, start: date, end: date, target_margin: float,
                              gmv_max_rec: dict | None) -> list[dict]:
    cur = _window(f, start, end)
    days = (end - start).days + 1
    out = []
    for p in sorted(cur["platform"].unique().to_list()) if not cur.is_empty() else []:
        k = _kpis(cur.filter(pl.col("platform") == p))
        gmv, profit, net_rev = k["gmv"] or 0, k["profit"] or 0, k["net_revenue"] or 0
        cm = profit / gmv if gmv else 0  # contribution before ads per 1đ GMV
        tgt_on_gmv = target_margin * (net_rev / gmv if gmv else 1)
        a = ads.filter((pl.col("platform") == p) & pl.col("day").is_between(start, end)).sort("day")
        spend = float(a["amount"].sum() or 0)
        attr = float(a["attributed_gmv"].fill_null(0).sum() or 0) if "attributed_gmv" in a.columns else 0
        has_attr = attr > 0
        roas_attr = attr / spend if spend and has_attr else None
        roas_total = gmv / spend if spend else None
        be = 1 / cm if cm > 0 else None
        target = 1 / (cm - tgt_on_gmv) if cm - tgt_on_gmv > 0.01 else None
        curve = _response_curve(a) if has_attr else None
        avg_spend = spend / max(a.height, 1)
        if curve and curve["b"] > 0 and curve["r2"] >= 0.1 and avg_spend:
            m_roas, m_method, conf = curve["b"] / avg_spend, f"đường cong log (R²={curve['r2']:.2f}, n={curve['n']})", "trung bình"
            if roas_attr and m_roas > roas_attr:
                # spend that follows demand inflates the slope; under diminishing returns marginal ≤ average
                m_roas, m_method = roas_attr * 0.85, m_method + " → chặn ở ROAS TB × 0,85 (chi tiêu đang chạy theo nhu cầu)"
        elif roas_attr:
            m_roas, m_method, conf = roas_attr * 0.7, "ROAS TB × 0,7 (giả định lợi suất giảm dần)", "thấp"
        else:
            m_roas, m_method, conf = None, "chưa có doanh thu quy cho ads", "thấp"
        if spend == 0:
            action, change = "Thử nghiệm", None
            rec_daily = round(gmv / days * 0.03) if gmv else 0
            why = "Chưa có chi phí ads: chạy thử 3% GMV/ngày trong 14 ngày để đo ROAS"
        elif m_roas is None or be is None:
            action, change, rec_daily = "Đo lường", 0.0, round(avg_spend)
            why = "Thiếu doanh thu quy cho ads hoặc biên âm — cần dữ liệu attribution trước khi tăng ngân sách"
        elif target and m_roas >= target * 1.2:
            action, change = "Tăng ngân sách", 0.25
            why = f"ROAS biên {m_roas:.1f} > mục tiêu {target:.1f}: mỗi 1đ thêm vẫn lãi trên mức biên mong muốn"
        elif m_roas >= be:
            action, change = "Giữ & tối ưu", 0.0
            why = f"ROAS biên {m_roas:.1f} trên hoà vốn {be:.1f} nhưng chưa đạt mục tiêu {target:.1f}" if target else \
                  f"ROAS biên {m_roas:.1f} trên hoà vốn {be:.1f}"
        else:
            action, change = "Giảm ngân sách", -0.3
            why = f"ROAS biên {m_roas:.1f} < hoà vốn {be:.1f}: đồng chi thêm đang lỗ — giảm và làm mới creative/target"
        if change is not None and spend:
            rec_daily = round(avg_spend * (1 + change))
        delta = (rec_daily - avg_spend) * 30 if spend else rec_daily * 30
        inc_gmv = delta * m_roas if m_roas else None
        row = {"platform": p, "label": PF.get(p, p), "gmv": _r(gmv), "profit_before_ads": _r(profit), "cm_rate": _r(cm, 4),
               "ads": _r(spend), "attributed_gmv": _r(attr) if has_attr else None, "tacos": _r(spend / gmv, 4) if gmv else None,
               "roas_attributed": _r(roas_attr, 2) if roas_attr else None, "roas_total": _r(roas_total, 2) if roas_total else None,
               "breakeven_roas": _r(be, 2) if be else None, "target_roas": _r(target, 2) if target else None,
               "marginal_roas": _r(m_roas, 2) if m_roas else None, "marginal_method": m_method, "confidence": conf,
               "avg_daily_spend": _r(avg_spend), "recommended_daily": rec_daily, "action": action, "why": why,
               "delta_month": _r(delta), "inc_gmv_month": _r(inc_gmv) if inc_gmv else None,
               "inc_profit_month": _r(inc_gmv * cm - delta) if inc_gmv else None}
        if p == "tiktok" and gmv_max_rec:
            row["platform_recommendation"] = {"daily_budget": gmv_max_rec.get("daily_budget"),
                                              "roas_target": gmv_max_rec.get("roas_target"), "as_of": gmv_max_rec.get("as_of")}
        out.append(row)
    return out


# ------------------------------------------------------------------------------------------ 3 products
def product_portfolio(products: list[dict], fc_skus: list[dict], snapshot: pl.DataFrame, low_margin: float,
                      high_return: float, days: int) -> list[dict]:
    demand = {s["sku"]: s.get("daily_demand") or 0 for s in fc_skus}
    trend = {s["sku"]: s.get("change") for s in fc_skus}
    snap = {}
    if not snapshot.is_empty():
        for r in snapshot.group_by("sku").agg(pl.col("stock").sum(), pl.col("views_30d").sum(), pl.col("rating").mean()).to_dicts():
            snap[r["sku"]] = r
    tot_profit = sum(max(p["profit"], 0) for p in products) or 1
    out = []
    for p in products:
        s = snap.get(p["sku"], {})
        dd = demand.get(p["sku"]) or p["qty"] / max(days, 1)
        cover = (s.get("stock") or 0) / dd if dd and s.get("stock") is not None else None
        views = s.get("views_30d")
        cvr = (p["qty"] / days * 30) / views if views else None
        growth = p.get("growth")
        m, rr = p["margin"] or 0, p["return_rate"] or 0
        if m < 0 or (m < low_margin and p["abc"] in ("A", "B")):
            action, move = "Tối ưu giá / combo", "Tăng giá 5–10%, gộp combo, giảm voucher; ngừng ads cho SKU này đến khi biên > ngưỡng"
        elif rr > high_return:
            action, move = "Sửa chất lượng / mô tả", f"Tỷ lệ hoàn {_pct(rr, 1)} > {_pct(high_return)}: rà mô tả, ảnh, đóng gói trước khi đẩy"
        elif p["bcg"] in ("Star", "Question mark") and m >= low_margin and (growth or 0) > 0:
            action, move = "Đẩy mạnh", "Dồn ngân sách ads/KOC, ưu tiên vị trí hiển thị, làm thêm video/LIVE"
        elif p["bcg"] == "Cash cow":
            action, move = "Duy trì / thu hoạch", "Giữ giá, giảm dần ads, dùng làm sản phẩm kéo traffic cho combo"
        else:
            action, move = "Thu hẹp", "Giảm ads, xả tồn bằng combo/flash sale, cân nhắc ngừng nhập"
        notes = []
        ease = 8
        if cover is not None and cover < LEAD_TIME_DAYS:
            notes.append(f"Chỉ còn {cover:.0f} ngày hàng (< {LEAD_TIME_DAYS} ngày nhập) → đặt hàng ngay")
            ease -= 4 if action == "Đẩy mạnh" else 1
        if cover is not None and cover > 90:
            notes.append(f"Tồn {cover:.0f} ngày → xả bằng combo/flash sale, giải phóng vốn")
        if action.startswith("Tối ưu"):
            ease = 6
        impact_raw = max(p["profit"], 0) / tot_profit * 10 if action in ("Đẩy mạnh", "Duy trì / thu hoạch") else \
            abs(min(p["profit"], 0)) / tot_profit * 10 + p["gmv"] / max(sum(x["gmv"] for x in products), 1) * 10
        impact = max(1, min(10, round(impact_raw * 2 + 1)))
        conf = max(1, min(10, round(math.log10(max(p["orders"], 1)) * 3.3)))
        out.append({"sku": p["sku"], "name": p["name"], "abc": p["abc"], "bcg": p["bcg"], "gmv": p["gmv"], "profit": p["profit"],
                    "margin": p["margin"], "growth": growth, "forecast_change": trend.get(p["sku"]), "return_rate": rr,
                    "daily_demand": _r(dd, 2), "stock": s.get("stock"), "days_cover": _r(cover, 1) if cover is not None else None,
                    "views_30d": views, "cvr": _r(cvr, 4) if cvr else None, "rating": _r(s.get("rating"), 1) if s.get("rating") else None,
                    "action": action, "move": move, "notes": notes,
                    "ice": {"impact": impact, "confidence": conf, "ease": max(1, ease)}, "priority": impact * conf * max(1, ease)})
    return sorted(out, key=lambda r: -r["priority"])


# ------------------------------------------------------------------------------------------ 4 channels
def channel_matrix(f: pl.DataFrame, start: date, end: date, market: dict | None, settle: dict[str, float]) -> list[dict]:
    cur, prev = _window(f, start, end), _window(f, *prev_period(start, end))
    total = _kpis(cur)["gmv"] or 1
    mk = (market or {}).get("platforms", {})
    out = []
    for p in sorted(cur["platform"].unique().to_list()) if not cur.is_empty() else []:
        k, pk = _kpis(cur.filter(pl.col("platform") == p)), _kpis(prev.filter(pl.col("platform") == p))
        growth = (k["gmv"] - pk["gmv"]) / pk["gmv"] if pk["gmv"] else None
        cm = k["profit"] / k["gmv"] if k["gmv"] else 0
        mg = (mk.get(p) or {}).get("growth")
        lag = settle.get(p)
        s_mg = 2 if mg is None else 3 if mg >= 0.3 else 2 if mg >= 0 else 1
        s_cm = 3 if cm >= 0.35 else 2 if cm >= 0.2 else 1
        s_cash = 2 if lag is None else 3 if lag <= 6 else 2 if lag <= 10 else 1
        attract = 0.5 * s_mg + 0.3 * s_cm + 0.2 * s_cash
        share = k["gmv"] / total
        s_g = 2 if growth is None else 3 if growth > 0.1 else 2 if growth >= 0 else 1
        s_sh = 3 if share >= 0.4 else 2 if share >= 0.15 else 1
        strength = 0.5 * s_g + 0.5 * s_sh
        hi = lambda v: v >= 2.34
        lo = lambda v: v < 1.67
        if (hi(attract) and not lo(strength)) or (hi(strength) and not lo(attract)):
            box, move = "Đầu tư tăng trưởng", "Tăng ngân sách và nội dung, mở rộng danh mục trên kênh này"
        elif lo(attract) and lo(strength) or (lo(attract) and not hi(strength)) or (lo(strength) and not hi(attract)):
            box, move = "Thu hoạch / giảm đầu tư", "Giữ hiện diện tối thiểu, chỉ chạy ads có ROAS > hoà vốn, ưu tiên hàng tồn"
        else:
            box, move = "Chọn lọc", "Đầu tư có chọn lọc vào SKU nhóm A, đo ROAS trước khi mở rộng"
        out.append({"platform": p, "label": PF.get(p, p), "gmv": k["gmv"], "share": _r(share, 4), "growth": _r(growth, 4) if growth is not None else None,
                    "cm_rate": _r(cm, 4), "settle_days": lag, "market_growth": mg, "market_share": (mk.get(p) or {}).get("share"),
                    "market_note": (mk.get(p) or {}).get("note"), "attractiveness": _r(attract, 2), "strength": _r(strength, 2),
                    "box": box, "move": move})
    return out


# ------------------------------------------------------------------------------------------ 5 content mix
def content_mix(traffic: pl.DataFrame, start: date, end: date, plan: dict | None) -> list[dict]:
    t = traffic.filter(pl.col("day").is_between(start, end))
    if t.is_empty():
        return []
    mid = start + (end - start) / 2
    plan_share = {}
    if plan:
        tk = (plan.get("channels") or {}).get("tiktok", {})
        src = tk.get("sources", {})
        tot = sum(src.values()) or 1
        for k, v in src.items():
            kk = "LIVE" if "LIVE" in k else "VIDEO" if "Video" in k else "PRODUCT_CARD" if "Thẻ" in k else None
            if kk:
                plan_share[kk] = plan_share.get(kk, 0) + v / tot
    out = []
    for p in t["platform"].unique().sort().to_list():
        tp = t.filter(pl.col("platform") == p)
        tot = float(tp["gmv"].sum() or 1)
        g = tp.group_by("source").agg([pl.col(c).sum() for c in ("gmv", "impressions", "page_views", "visitors", "buyers")])
        early = dict(tp.filter(pl.col("day") <= mid).group_by("source").agg(pl.col("gmv").sum()).iter_rows())
        late = dict(tp.filter(pl.col("day") > mid).group_by("source").agg(pl.col("gmv").sum()).iter_rows())
        te, tl = sum(early.values()) or 1, sum(late.values()) or 1
        for r in g.sort("gmv", descending=True).to_dicts():
            s = r["source"]
            out.append({"platform": p, "source": s, "label": SOURCE_LABEL.get(s, s), "gmv": _r(r["gmv"]),
                        "share": _r(r["gmv"] / tot, 4), "share_change": _r(late.get(s, 0) / tl - early.get(s, 0) / te, 4),
                        "cvr": _r(r["buyers"] / r["visitors"], 4) if r["visitors"] else None,
                        "ctr": _r(r["page_views"] / r["impressions"], 4) if r["impressions"] else None,
                        "gpm": _r(r["gmv"] / r["impressions"] * 1000) if r["impressions"] else None,
                        "plan_share": _r(plan_share.get(s), 4) if p == "tiktok" and s in plan_share else None})
    return out


# ------------------------------------------------------------------------------------------ 6 customers
def customer_economics(f: pl.DataFrame, orders: pl.DataFrame, ads: pl.DataFrame, today: date, rfm: dict) -> dict:
    yr = _window(f, today - timedelta(days=364), today)
    k = _kpis(yr)
    buyers = orders.filter(pl.col("buyer_id").is_not_null() & (pl.col("status") != "CANCELLED"))
    n_cust = buyers["buyer_id"].n_unique() if not buyers.is_empty() else 0
    cm = k["profit"] / k["gmv"] if k["gmv"] else 0
    clv = (k["gmv"] / n_cust) * cm if n_cust else None
    first = buyers.group_by("buyer_id").agg(pl.col("created_at").min()) if n_cust else None
    start30 = today - timedelta(days=29)
    new30 = first.filter(pl.col("created_at").dt.date() >= start30).height if first is not None else 0
    spend30 = float(ads.filter(pl.col("day") >= start30)["amount"].sum() or 0)
    cac = spend30 / new30 if new30 else None
    segs = {s["segment"]: s for s in rfm.get("segments", [])}
    return {"customers_12m": n_cust, "repeat_rate": rfm.get("repeat_rate"), "clv_contribution": _r(clv) if clv else None,
            "max_cac": _r(clv / 3) if clv else None, "new_customers_30d": new30, "blended_cac": _r(cac) if cac else None,
            "ltv_cac": _r(clv / cac, 2) if clv and cac else None,
            "at_risk": segs.get("At risk", {}).get("customers"), "at_risk_revenue": segs.get("At risk", {}).get("revenue"),
            "champions": segs.get("Champions", {}).get("customers")}


# ------------------------------------------------------------------------------------------ 7 seasonality
def seasonality(f: pl.DataFrame, today: date, events: list[dict]) -> dict:
    h = _window(f, today - timedelta(days=364), today - timedelta(days=1))
    if h.is_empty():
        return {"weekday": [], "uplift": {}, "events": []}
    d = h.group_by("day").agg(pl.col("gmv").sum()).with_columns(
        wd=pl.col("day").dt.weekday(), dd=(pl.col("day").dt.day() == pl.col("day").dt.month()),
        pay=pl.col("day").dt.day() == 25)
    normal = d.filter(~pl.col("dd") & ~pl.col("pay"))
    base = float(normal["gmv"].median() or 1)
    wd = normal.group_by("wd").agg(pl.col("gmv").mean()).sort("wd")
    names = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]
    weekday = [{"day": names[r["wd"] - 1], "index": _r(r["gmv"] / base, 2)} for r in wd.to_dicts()]
    up_dd = float(d.filter(pl.col("dd"))["gmv"].mean() or base) / base
    up_pay = float(d.filter(pl.col("pay"))["gmv"].mean() or base) / base
    ev = []
    for e in events:
        dt = date.fromisoformat(e["date"])
        if not today <= dt <= today + timedelta(days=75):
            continue
        u = e.get("uplift") or (up_dd if dt.day == dt.month else up_pay if dt.day == 25 else 1.3)
        ev.append({"date": dt, "name": e["name"], "days_to": (dt - today).days, "uplift": _r(u, 2),
                   "prep_from": dt - timedelta(days=5 if u >= 2 else 3)})
    return {"weekday": weekday, "uplift": {"double_day": _r(up_dd, 2), "payday": _r(up_pay, 2)},
            "events": sorted(ev, key=lambda x: x["date"])}


# ------------------------------------------------------------------------------------------ market trends
def trends(signal: dict | None, plan: dict | None, products: list[dict]) -> dict:
    if not signal:
        return {"hashtags": [], "as_of": None}
    kws = set(CATEGORY_TAGS)
    names = [s["name"] for s in (plan or {}).get("skus", [])] + [s.get("group", "") for s in (plan or {}).get("skus", [])] \
        + [p["name"] for p in products]
    for n in names:
        words = [_ascii(x) for x in re.split(r"[\s,&/-]+", n) if x]
        words = [w for w in words if w and not any(c.isdigit() for c in w)]
        kws.update(w for w in words if len(w) >= 5 and w not in STOP)
        kws.update(a + b for a, b in zip(words, words[1:]) if len(a + b) >= 5 and a not in STOP and b not in STOP)
    rel = []
    for h in signal.get("hashtags", []):
        name = h["hashtag"]
        hit = sorted(k for k in kws if name.startswith(k) or name.endswith(k) or (len(k) >= 7 and k in name))
        if hit:
            rel.append({**h, "matched": hit[:3], "is_new": h.get("rank_change") == "NEW"})
    return {"as_of": signal.get("as_of"), "country": signal.get("country"), "category": signal.get("category"),
            "hashtags": rel[:25], "top": signal.get("hashtags", [])[:10]}


# ------------------------------------------------------------------------------------------ assemble
def build(*, f, orders, ads, traffic, snapshot, products, fc, rfm, cash, signals, plan, health, start, end, today, th) -> dict:
    days = (end - start).days + 1
    budget = unit_economics_and_budget(f, ads, start, end, th["target_net_margin_pct"] / 100,
                                       (signals.get("tiktok_gmv_max_recommend") or {}).get("data"))
    portfolio = product_portfolio(products, fc.get("skus", []), snapshot, th["low_margin_pct"] / 100,
                                  th["high_return_pct"] / 100, days)
    settle = {r["platform"]: r.get("avg_settle_days") for r in cash.get("settle_lag", [])}
    channels = channel_matrix(f, start, end, (signals.get("ecom_market_vn") or {}).get("data"), settle)
    mix = content_mix(traffic, start, end, plan)
    cust = customer_economics(f, orders, ads, today, rfm)
    season = seasonality(f, today, ((signals.get("calendar_vn") or {}).get("data") or {}).get("events", []))
    trend = trends((signals.get("tiktok_trending_food_vn") or {}).get("data"), plan, products)

    recs: list[dict] = []
    W = {"cao": 1.0, "trung bình": 0.7, "thấp": 0.45}

    def add(area, title, detail, action, impact, conf, method):
        recs.append({"area": area, "title": title, "detail": detail, "action": action, "impact_month": _r(impact) if impact else None,
                     "confidence": conf, "method": method, "score": (abs(impact or 0) + 1) * W[conf]})

    for b in budget:
        if b["action"] == "Tăng ngân sách":
            add("Ngân sách marketing", f"Tăng ads {b['label']} +25%: {_vnd(b['avg_daily_spend'])} → {_vnd(b['recommended_daily'])}/ngày",
                b["why"] + f". Dự kiến +{_vnd(b['inc_gmv_month'] or 0)} GMV/tháng.",
                "Tăng từng bước 20–25%/tuần để không reset learning; giữ ROAS mục tiêu " + str(b["target_roas"]),
                b["inc_profit_month"], b["confidence"], "Unit economics + ROAS biên (equi-marginal)")
        elif b["action"] == "Giảm ngân sách":
            saved = -(b["delta_month"] or 0)
            add("Ngân sách marketing", f"Giảm ads {b['label']} −30%: {_vnd(b['avg_daily_spend'])} → {_vnd(b['recommended_daily'])}/ngày",
                b["why"] + ".", "Tắt nhóm quảng cáo ROAS thấp nhất, chuyển ngân sách sang kênh có ROAS biên cao hơn",
                saved - (saved * (b["marginal_roas"] or 0) * b["cm_rate"]), b["confidence"], "Break-even ROAS")
        elif b["action"] in ("Đo lường", "Thử nghiệm"):
            add("Ngân sách marketing", f"{b['action']} ads {b['label']}", b["why"], "Bật theo dõi doanh thu quy cho ads (API) hoặc nhập tay",
                None, "thấp", "Unit economics")
        pr = b.get("platform_recommendation")
        if pr and pr.get("roas_target") and b["breakeven_roas"] and pr["roas_target"] < b["breakeven_roas"]:
            add("Ngân sách marketing", f"TikTok gợi ý GMV Max {_vnd(pr['daily_budget'])}/ngày, ROAS {pr['roas_target']} — chưa nên làm theo",
                f"ROAS {pr['roas_target']} thấp hơn hoà vốn {b['breakeven_roas']} của shop; ngân sách gợi ý gấp "
                f"{pr['daily_budget'] / b['avg_daily_spend']:.1f} lần hiện tại.",
                f"Giữ ROAS target ≥ {b['target_roas'] or b['breakeven_roas']} khi cài GMV Max; tăng ngân sách theo bậc nếu ROAS giữ được",
                None, "cao", "Break-even ROAS vs khuyến nghị nền tảng")

    for p in portfolio[:12]:
        if p["action"] in ("Đẩy mạnh", "Tối ưu giá / combo", "Sửa chất lượng / mô tả") or p["notes"]:
            imp = p["profit"] * 0.2 if p["action"] == "Đẩy mạnh" else -p["profit"] if p["profit"] < 0 else p["gmv"] * 0.03
            conf = "cao" if p["ice"]["confidence"] >= 7 else "trung bình" if p["ice"]["confidence"] >= 4 else "thấp"
            add("Sản phẩm", f"{p['action']}: {p['sku']} · {p['name']}",
                f"ABC {p['abc']}, BCG {p['bcg']}, biên {_pct(p['margin'], 1)}, tăng trưởng {_pct(p['growth'])}"
                + (f", còn {p['days_cover']:.0f} ngày hàng" if p["days_cover"] is not None else "") + ". " + " ".join(p["notes"]),
                p["move"], imp * (30 / days), conf, "ABC × BCG × biên × tồn kho, xếp hạng ICE")

    for c in channels:
        if c["box"] != "Chọn lọc":
            add("Kênh / thị trường", f"{c['label']}: {c['box']}",
                f"Tăng trưởng của shop {_pct(c['growth'])} (thị trường {_pct(c['market_growth'])}), tỷ trọng {_pct(c['share'])}, "
                f"biên đóng góp {_pct(c['cm_rate'])}, tiền về sau {c['settle_days'] or '–'} ngày.",
                c["move"], None, "trung bình" if c["market_growth"] is not None else "thấp", "Ma trận GE-McKinsey (rút gọn)")

    tk = [m for m in mix if m["platform"] == "tiktok"]
    if len(tk) >= 2:
        best = max(tk, key=lambda m: m["cvr"] or 0)
        big = max(tk, key=lambda m: m["share"])
        if best["source"] != big["source"] and best["cvr"] and big["cvr"] and best["cvr"] > big["cvr"] * 1.3:
            add("Nội dung", f"Tăng {best['label']}: CVR {_pct(best['cvr'], 1)} gấp {best['cvr'] / big['cvr']:.1f} lần {big['label']}",
                f"{best['label']} chỉ chiếm {_pct(best['share'])} GMV TikTok (xu hướng {best['share_change'] * 100:+.1f} điểm %), "
                f"trong khi {big['label']} chiếm {_pct(big['share'])}.",
                f"Tăng tần suất {best['label']} (khung 20–22h), gắn SKU nhóm A; giữ {big['label']} để kéo traffic",
                best["gmv"] * 0.2 * (30 / days), "trung bình", "Phễu chuyển đổi theo nguồn traffic (TikTok Shop Analytics API)")
        for m in tk:
            if m["plan_share"] is not None and abs(m["share"] - m["plan_share"]) > 0.15:
                add("Nội dung", f"{m['label']} lệch kế hoạch: thực tế {_pct(m['share'])} vs kế hoạch {_pct(m['plan_share'])}",
                    "Cơ cấu nguồn doanh thu TikTok khác Masterfile — kế hoạch kênh cần điều chỉnh hoặc thúc nguồn đang thiếu.",
                    "Rà lại số KOC/video affiliate và lịch LIVE so với kế hoạch", None, "trung bình", "So sánh cơ cấu với kế hoạch")

    if cust["ltv_cac"] is not None:
        good = cust["ltv_cac"] >= 3
        add("Khách hàng", f"LTV:CAC = {cust['ltv_cac']} ({'tốt' if good else 'dưới chuẩn 3:1'})",
            f"Giá trị đóng góp 12 tháng/khách {_vnd(cust['clv_contribution'])}, CAC pha trộn {_vnd(cust['blended_cac'])} "
            f"({cust['new_customers_30d']} khách mới/30 ngày). CAC tối đa nên ≤ {_vnd(cust['max_cac'])}.",
            "Còn dư địa tăng chi phí thu hút khách" if good else "Giảm chi phí thu hút khách, tăng mua lại (voucher lần 2, combo)",
            None, "trung bình", "CLV / CAC (quy tắc 3:1)")
    if cust.get("at_risk"):
        add("Khách hàng", f"Win-back {cust['at_risk']} khách 'At risk'",
            f"Nhóm này từng chi {_vnd(cust['at_risk_revenue'] or 0)}; chưa mua lại gần đây.",
            "Gửi voucher quay lại qua chat sàn/Zalo OA, ưu tiên trước đợt sale gần nhất", (cust["at_risk_revenue"] or 0) * 0.05,
            "thấp", "RFM")

    for e in season["events"][:4]:
        if e["uplift"] >= 1.4:
            add("Lịch bán hàng", f"{e['name']} ({e['date'].strftime('%d/%m')}, còn {e['days_to']} ngày): doanh số ×{e['uplift']}",
                f"Theo lịch sử của shop, ngày này bán gấp {e['uplift']} lần ngày thường.",
                f"Từ {e['prep_from'].strftime('%d/%m')}: tăng tồn kho SKU nhóm A, nâng ngân sách ads ×{min(e['uplift'], 2.5):.1f} trong 3 ngày quanh sự kiện, "
                "lên lịch LIVE/video trước 2–3 ngày", None, "trung bình", "Chỉ số mùa vụ từ dữ liệu bán")

    if trend["hashtags"]:
        new = [h for h in trend["hashtags"] if h["is_new"]][:5] or trend["hashtags"][:5]
        add("Xu hướng thị trường", "Hashtag đang lên trong ngành: " + ", ".join("#" + h["hashtag"] for h in new),
            f"TikTok VN · {trend['category']} · 30 ngày (cập nhật {trend['as_of']}). Hashtag gắn với danh mục sản phẩm của shop.",
            "Đưa các hashtag này vào video/LIVE, brief KOC theo chủ đề tương ứng", None, "trung bình", "TikTok trending hashtags (Marketing API)")

    if health and health.get("overall"):
        o = health["overall"]
        if o["status"] != "good" and o.get("need_per_day"):
            run = o["actual"] / max(health["days_elapsed"], 1)
            gap_day = max(o["need_per_day"] - run, 0)
            blended = [b for b in budget if b.get("marginal_roas")]
            mroas = max((b["marginal_roas"] for b in blended), default=None)
            add("Kế hoạch tháng", f"Thiếu {_vnd(gap_day)}/ngày so với nhịp cần để đạt kế hoạch",
                f"Cần {_vnd(o['need_per_day'])}/ngày, đang bán {_vnd(run)}/ngày.",
                (f"Nếu bù bằng ads ở ROAS biên {mroas}: cần thêm ~{_vnd(gap_day / mroas)}/ngày ngân sách" if mroas else
                 "Bù bằng LIVE/KOC và đợt sale giữa tháng"), gap_day * health["days_remaining"] * 0.1, "trung bình", "Plan gap vs run-rate")

    recs.sort(key=lambda r: -r["score"])
    for i, r in enumerate(recs):
        r["rank"] = i + 1
    return {"period": {"start": start, "end": end, "days": days}, "recommendations": recs, "budget": budget,
            "portfolio": portfolio, "channels": channels, "content_mix": mix, "customers": cust, "seasonality": season,
            "trends": trend}
