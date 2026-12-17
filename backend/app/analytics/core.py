"""Pure analytics on Polars frames (no DB) so everything is unit-testable.

Money model per order line (fees allocated by line share of order gross):
  net_revenue = line_gross - seller_discount            (0 if cancelled/returned)
  profit      = net_revenue - commission - transaction - service - seller_shipping - cogs - return_loss
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

import polars as pl

DONE = ["DELIVERED", "COMPLETED"]
OPEN = ["UNPAID", "TO_SHIP", "SHIPPING"]


def _r(x, nd=0):
    return None if x is None else round(float(x), nd)


def to_records(df: pl.DataFrame) -> list[dict]:
    return df.to_dicts()


# ----------------------------------------------------------------------------- facts
BARCODE_CUTOVER = date(2026, 12, 1)  # từ đơn tháng 12, SKU sàn = barcode; đơn trước đó dùng alias mã cũ


def fact_lines(orders: pl.DataFrame, items: pl.DataFrame, settlements: pl.DataFrame,
               costs: pl.DataFrame, tz: str, aliases: pl.DataFrame | None = None) -> pl.DataFrame:
    """costs: sku = barcode. aliases: alias_sku → sku (barcode), chỉ áp dụng cho đơn trước BARCODE_CUTOVER."""
    for c in ("platform_discount", "buyer_shipping_fee"):  # dữ liệu cũ chưa có cột: coi như 0
        if c not in orders.columns:
            orders = orders.with_columns(pl.lit(0.0).alias(c))
    o = orders.with_columns(pl.col("created_at").dt.convert_time_zone(tz).dt.date().alias("day"))
    s = settlements.select("platform", "order_id", pl.col("amount").alias("settle_amount"))
    bc = costs.select(pl.col("sku").alias("cost_key"), "cost_price")
    if aliases is not None and not aliases.is_empty():
        al = (aliases.join(bc, left_on="sku", right_on="cost_key", how="inner")
              .select(pl.col("alias_sku").alias("cost_key"), pl.col("cost_price").alias("alias_cost")))
    else:
        al = pl.DataFrame(schema={"cost_key": pl.String, "alias_cost": pl.Float64})
    # Combo: CB-<barcode>-<n> = n sản phẩm có barcode đó → cost = n × cost(barcode)
    combo = pl.col("sku").str.extract_groups(r"^CB-(\d+)-(\d+)$")
    # Combo mã cũ: <n><mã cũ> (ví dụ 2BRBKHT100) = n × mã cũ; chỉ áp dụng khi mã cũ có trong alias
    old = pl.col("sku").str.extract_groups(r"^(\d+)([A-Z][A-Z0-9]*)$")
    alias_keys = pl.Series(aliases["alias_sku"].to_list() if aliases is not None and not aliases.is_empty() else [],
                           dtype=pl.String)
    is_old = old.struct.field("2").is_in(pl.lit(alias_keys, dtype=pl.String).implode())
    items = items.with_columns(
        cost_key=pl.coalesce(combo.struct.field("1"), pl.when(is_old).then(old.struct.field("2")), pl.col("sku")),
        units=pl.coalesce(combo.struct.field("2").cast(pl.Float64),
                          pl.when(is_old).then(old.struct.field("1").cast(pl.Float64)), pl.lit(1.0)),
    )
    f = (
        items.join(o, on=["platform", "order_id"], how="inner")
        .join(s, on=["platform", "order_id"], how="left")
        .join(bc, on="cost_key", how="left")
        .join(al, on="cost_key", how="left")
        .with_columns(cost_price=(pl.when(pl.col("day") < BARCODE_CUTOVER)
                      .then(pl.coalesce("cost_price", "alias_cost")).otherwise(pl.col("cost_price"))) * pl.col("units"))
        .with_columns(line_gross=pl.col("quantity") * pl.col("unit_price"))
        .with_columns(
            # đơn không doanh thu (hàng mẫu): chia đều phí/ship cho các dòng để không bị mất chi phí
            share=pl.when(pl.col("gross_amount") > 0)
            .then(pl.col("line_gross") / pl.col("gross_amount"))
            .otherwise(1.0 / pl.len().over(["platform", "order_id"])),
            is_cancelled=pl.col("status") == "CANCELLED",
            is_returned=pl.col("status") == "RETURNED",
        )
        .with_columns(valid=~(pl.col("is_cancelled") | pl.col("is_returned")))
    )
    v = pl.col("valid").cast(pl.Float64)
    sh = pl.col("share")
    f = f.with_columns(
        gmv=pl.when(pl.col("is_cancelled")).then(0.0).otherwise(pl.col("line_gross")),
        net_revenue=v * (pl.col("line_gross") - sh * pl.col("seller_discount")),
        seller_disc=v * sh * pl.col("seller_discount"),
        commission=v * sh * pl.col("commission_fee"),
        transaction=v * sh * pl.col("transaction_fee"),
        service=v * sh * pl.col("service_fee"),
        shipping=(~pl.col("is_cancelled")).cast(pl.Float64) * sh * pl.col("shipping_fee_seller"),
        cogs=v * pl.col("quantity") * pl.col("cost_price").fill_null(0.0),
        return_loss=pl.col("is_returned").cast(pl.Float64) * sh
        * (-pl.col("settle_amount").fill_null(0.0)).clip(lower_bound=0),
        qty=pl.when(pl.col("valid")).then(pl.col("quantity")).otherwise(0),
        okey=pl.concat_str("platform", "order_id"),
        # GMV người mua trả = giá sản phẩm sau giảm giá người bán & sàn (sub_total) + phí ship người mua trả
        paid_gmv=pl.when(pl.col("is_cancelled")).then(0.0).otherwise(
            pl.col("line_gross") - sh * pl.col("seller_discount") - sh * pl.col("platform_discount")
            + sh * pl.col("buyer_shipping_fee")),
    )
    # Đơn chưa quyết toán: TikTok chưa trả hoa hồng/phí dịch vụ. Ước tính theo tỷ lệ thực tế của đơn đã quyết toán
    # (phí / doanh thu thuần của dòng đã quyết toán, cùng kỳ dữ liệu). Các dòng này được đánh dấu provisional.
    settled = pl.col("settle_amount").is_not_null() & pl.col("valid")
    # tỷ lệ chỉ lấy từ đơn có doanh thu (đơn mẫu không có net_revenue nên loại khỏi cả tử số lẫn mẫu số)
    rate_rows = f.filter(settled & (pl.col("gross_amount") > 0))
    base = rate_rows["net_revenue"].sum() or 0.0
    rc = (rate_rows["commission"].sum() / base) if base > 0 else 0.0
    rs = (rate_rows["service"].sum() / base) if base > 0 else 0.0
    f = f.with_columns(provisional=pl.col("valid") & pl.col("settle_amount").is_null()).with_columns(
        commission=pl.when("provisional").then(rc * pl.col("net_revenue")).otherwise(pl.col("commission")),
        service=pl.when("provisional").then(rs * pl.col("net_revenue")).otherwise(pl.col("service")),
    ).with_columns(provisional_fee=pl.when("provisional").then(pl.col("commission") + pl.col("service")).otherwise(0.0))
    f = f.with_columns(
        profit=pl.col("net_revenue") - pl.col("commission") - pl.col("transaction") - pl.col("service")
        - pl.col("shipping") - pl.col("cogs") - pl.col("return_loss"),
        # chi phí hàng mẫu KOC: đơn không doanh thu (gross = 0) → phí COD/ship/sàn + giá cost; đã nằm trong profit
        sample_cost=pl.when(pl.col("valid") & (pl.col("gross_amount") <= 0)).then(
            pl.col("commission") + pl.col("transaction") + pl.col("service") + pl.col("shipping") + pl.col("cogs")
        ).otherwise(0.0),
    )
    return f


def _window(f: pl.DataFrame, start: date, end: date) -> pl.DataFrame:
    return f.filter(pl.col("day").is_between(start, end))


_SUMS = ["gmv", "net_revenue", "seller_disc", "commission", "transaction", "service", "shipping",
         "cogs", "return_loss", "profit", "provisional_fee", "sample_cost"]


def _kpis(f: pl.DataFrame) -> dict:
    if f.is_empty():
        return {k: 0 for k in ["gmv", "net_revenue", "profit", "provisional_fee", "sample_cost", "orders", "aov", "margin",
                                "cancel_rate", "return_rate", "qty"]}
    orders = f.group_by("okey").agg(pl.col("is_cancelled").first(), pl.col("is_returned").first(),
                                    pl.col("gmv").sum())
    n = orders.height
    placed = orders.filter(~pl.col("is_cancelled")).height
    s = f.select([pl.col(c).sum() for c in _SUMS + ["qty"]]).row(0, named=True)
    return {
        "gmv": _r(s["gmv"]), "net_revenue": _r(s["net_revenue"]), "profit": _r(s["profit"]),
        "provisional_fee": _r(s["provisional_fee"]), "sample_cost": _r(s["sample_cost"]),
        "orders": placed, "qty": int(s["qty"]),
        "aov": _r(s["gmv"] / placed) if placed else 0,
        "margin": _r(s["profit"] / s["net_revenue"], 4) if s["net_revenue"] else 0,
        "cancel_rate": _r(orders["is_cancelled"].sum() / n, 4),
        "return_rate": _r(orders["is_returned"].sum() / placed, 4) if placed else 0,
    }


def _pct(cur, prev):
    return _r((cur - prev) / prev, 4) if prev else None


# ----------------------------------------------------------------------------- overview
def prev_period(start: date, end: date) -> tuple[date, date]:
    n = (end - start).days + 1
    return start - timedelta(days=n), start - timedelta(days=1)


def _with_ads(k: dict, ads: pl.DataFrame | None, start: date, end: date) -> dict:
    spend = 0.0
    gm_cost = gm_rev = 0.0
    if ads is not None and not ads.is_empty():
        a = ads.filter(pl.col("day").is_between(start, end))
        spend = float(a["amount"].sum() or 0)
        if "gmvmax_cost" in a.columns:
            gm = a.with_columns(pl.col("gmvmax_cost").fill_null(0.0))
            gm_cost = float(gm["gmvmax_cost"].sum() or 0)
            gm_rev = float(gm.filter(pl.col("gmvmax_cost") > 0)["attributed_gmv"].fill_null(0.0).sum() or 0)
    k = dict(k)
    k["ads"] = _r(spend)
    k["net_profit"] = _r((k.get("profit") or 0) - spend)
    k["net_margin"] = _r(k["net_profit"] / k["net_revenue"], 4) if k.get("net_revenue") else 0
    # ROAS tổng: GMV shop / toàn bộ chi phí ads (gồm chiến dịch không phải GMV Max)
    k["roas"] = _r(k["gmv"] / spend, 2) if spend else None
    # ROAS GMV Max: doanh thu GMV Max (gross_revenue) / chi phí GMV Max
    k["gmvmax_ads"] = _r(gm_cost)
    k["roas_gmvmax"] = _r(gm_rev / gm_cost, 2) if gm_cost else None
    return k


def gmv_by_day(orders: pl.DataFrame, traffic: pl.DataFrame | None, start: date, end: date,
               platform: str | None = None) -> pl.DataFrame:
    """GMV theo (ngày, sàn). Ưu tiên Shop Performance (ngày đã công bố, gmv > 0); ngày chưa có thì dùng
    GMV đơn thành công (không hủy, không hoàn). Cột src = shop_performance | orders."""
    o = orders.filter(pl.col("day").is_between(start, end) & ~pl.col("is_returned"))
    if platform is not None:
        o = o.filter(pl.col("platform") == platform)
    od = o.group_by("day", "platform").agg(pl.col("paid_gmv").sum().alias("order_gmv"))
    if traffic is not None and not traffic.is_empty():
        t = traffic.filter(pl.col("day").is_between(start, end) & (pl.col("gmv") > 0))
        if platform is not None:
            t = t.filter(pl.col("platform") == platform)
        t = t.group_by("day", "platform").agg(pl.col("gmv").sum().alias("shop_gmv"))
    else:
        t = pl.DataFrame(schema={"day": pl.Date, "platform": pl.String, "shop_gmv": pl.Float64})
    j = od.join(t, on=["day", "platform"], how="full", coalesce=True)
    return j.with_columns(
        gmv=pl.coalesce("shop_gmv", "order_gmv").fill_null(0.0),
        src=pl.when(pl.col("shop_gmv").is_not_null()).then(pl.lit("shop_performance")).otherwise(pl.lit("orders")),
    ).sort("day")


def _gmv_source(series: pl.DataFrame) -> tuple[float, str]:
    if series.is_empty():
        return 0.0, "orders"
    srcs = set(series["src"].unique().to_list())
    label = "shop_performance" if srcs == {"shop_performance"} else "orders" if srcs == {"orders"} else "mixed"
    return float(series["gmv"].sum()), label


def _roas_daily(series_all: pl.DataFrame, ads: pl.DataFrame | None, start: date, end: date) -> list[dict]:
    """Bảng ROAS theo ngày: ROAS tổng (GMV / tất cả ads) và ROAS GMV Max (doanh thu GMV Max / chi phí GMV Max)."""
    g = (series_all.group_by("day").agg(pl.col("gmv").sum().alias("gmv")) if not series_all.is_empty()
         else pl.DataFrame(schema={"day": pl.Date, "gmv": pl.Float64}))
    if ads is None or ads.is_empty():
        a = pl.DataFrame(schema={"day": pl.Date, "ads": pl.Float64, "gmvmax_ads": pl.Float64, "gmvmax_rev": pl.Float64})
    else:
        x = ads.filter(pl.col("day").is_between(start, end))
        if "gmvmax_cost" not in x.columns:
            x = x.with_columns(pl.lit(0.0).alias("gmvmax_cost"))
        x = x.with_columns(pl.col("gmvmax_cost").fill_null(0.0), pl.col("attributed_gmv").fill_null(0.0))
        a = x.group_by("day").agg(
            pl.col("amount").sum().alias("ads"),
            pl.col("gmvmax_cost").sum().alias("gmvmax_ads"),
            pl.col("attributed_gmv").filter(pl.col("gmvmax_cost") > 0).sum().alias("gmvmax_rev"))
    j = g.join(a, on="day", how="full", coalesce=True).fill_null(0.0).sort("day")
    rows = []
    for r in j.iter_rows(named=True):
        if not (r["gmv"] or r["ads"]):
            continue
        rows.append({
            "day": r["day"], "gmv": _r(r["gmv"]), "ads": _r(r["ads"]),
            "roas": _r(r["gmv"] / r["ads"], 2) if r["ads"] else None,
            "gmvmax_ads": _r(r["gmvmax_ads"]),
            "roas_gmvmax": _r(r["gmvmax_rev"] / r["gmvmax_ads"], 2) if r["gmvmax_ads"] else None,
        })
    return rows


# Ngưỡng đề xuất ads (xem docs/business/kpi-formulas.md, mục Phân tích ads)
ADS_TREND_MIN_DAYS = 14      # cần ≥ 14 ngày để so 7 ngày gần nhất với 7 ngày trước đó
ADS_ROAS_DROP_ALERT = 0.25   # ROAS giảm > 25% → cảnh báo
ADS_BASIC_SHARE_WARN = 0.20  # chi BASIC ≥ 20% tổng ads mà không đo được doanh thu → cảnh báo
ADS_CTR_MIN = 0.01           # CTR BASIC < 1% → cảnh báo (chỉ khi đủ impressions)
ADS_MIN_IMPR = 1000


def _confidence(days: int) -> str:
    return "cao" if days >= 7 else "trung bình" if days >= 3 else "thấp"


def ads_channels(ads: pl.DataFrame | None, start: date, end: date, min_roas: float) -> dict:
    """Phân tích ads theo channel TikTok: GMV Max (có doanh thu gross_revenue) và BASIC (chỉ có chi, impressions, clicks).
    Channel = loại chiến dịch. Chỉ dùng dữ liệu API đã lưu trong ad_spend; không ước tính doanh thu BASIC."""
    days: dict = {}
    if ads is not None and not ads.is_empty():
        a = ads.filter((pl.col("platform") == "tiktok") & pl.col("day").is_between(start, end))
        for r in a.iter_rows(named=True):
            d = days.setdefault(r["day"], {"amount": 0.0, "gm": 0.0, "gm_rev": 0.0, "imp": 0.0, "clk": 0.0})
            gm = r.get("gmvmax_cost") or 0.0
            d["amount"] += r["amount"] or 0.0
            d["gm"] += gm
            d["imp"] += r.get("impressions") or 0.0
            d["clk"] += r.get("clicks") or 0.0
            if gm > 0:
                d["gm_rev"] += r.get("attributed_gmv") or 0.0
    daily = []
    for day in sorted(days):
        d = days[day]
        basic = max(d["amount"] - d["gm"], 0.0)
        daily.append({"day": day, "gm_spend": _r(d["gm"]), "basic_spend": _r(basic), "gm_revenue": _r(d["gm_rev"]),
                      "roas_gmvmax": _r(d["gm_rev"] / d["gm"], 2) if d["gm"] > 0 else None,
                      "impressions": _r(d["imp"]), "clicks": _r(d["clk"]), "gm_days": int(d["gm"] > 0),
                      "gm_wasted": int(d["gm"] > 0 and d["gm_rev"] <= 0), "gm_wasted_spend": _r(d["gm"]) if d["gm"] > 0 and d["gm_rev"] <= 0 else 0})
    total = sum(x["gm_spend"] + x["basic_spend"] for x in daily)
    gm_spend = sum(x["gm_spend"] for x in daily)
    gm_rev = sum(x["gm_revenue"] for x in daily)
    b_spend = sum(x["basic_spend"] for x in daily)
    imp = sum(x["impressions"] for x in daily)
    clk = sum(x["clicks"] for x in daily)
    gm_days = sum(x["gm_days"] for x in daily)
    wasted_days = sum(x["gm_wasted"] for x in daily)
    wasted_spend = sum(x["gm_wasted_spend"] for x in daily)
    basic_days = sum(1 for x in daily if x["basic_spend"] > 0)
    roas = gm_rev / gm_spend if gm_spend else None
    channels = [
        {"channel": "tiktok_gmvmax", "label": "TikTok GMV Max", "spend": _r(gm_spend), "share": _r(gm_spend / total, 4) if total else None,
         "revenue": _r(gm_rev), "roas": _r(roas, 2) if roas is not None else None, "days": gm_days,
         "impressions": None, "clicks": None, "ctr": None, "cpm": None, "cpc": None},
        {"channel": "tiktok_basic", "label": "TikTok BASIC (không GMV Max)", "spend": _r(b_spend), "share": _r(b_spend / total, 4) if total else None,
         "revenue": None, "roas": None, "days": basic_days,
         "impressions": _r(imp), "clicks": _r(clk), "ctr": _r(clk / imp, 4) if imp else None,
         "cpm": _r(b_spend / imp * 1000) if imp else None, "cpc": _r(b_spend / clk) if clk else None},
    ]
    rec = []
    n_days = (end - start).days + 1
    conf = _confidence(gm_days)
    if gm_spend > 0 and roas is not None:
        if roas < min_roas:
            rec.append({"level": "danger", "title": "ROAS GMV Max dưới ngưỡng",
                        "detail": f"ROAS {roas:.2f} < ngưỡng {min_roas:g}. Cách tính: doanh thu GMV Max / chi GMV Max trong kỳ. "
                                  f"Đề xuất: giảm ngân sách hoặc rà các sản phẩm/video chi nhiều nhưng doanh thu thấp. Độ tin cậy: {conf} ({gm_days} ngày có chi)."})
        elif roas >= min_roas * 1.5:
            rec.append({"level": "success", "title": "GMV Max hiệu quả, có thể tăng ngân sách từng bước",
                        "detail": f"ROAS {roas:.2f} ≥ 1,5 × ngưỡng {min_roas:g}. Cách tính: như trên. Đề xuất: tăng ngân sách từng bước và theo dõi lại ROAS sau 7 ngày. Độ tin cậy: {conf}."})
    if n_days >= ADS_TREND_MIN_DAYS and gm_days:
        last = [x for x in daily if x["day"] > end - timedelta(days=7)]
        prev = [x for x in daily if end - timedelta(days=14) < x["day"] <= end - timedelta(days=7)]
        def r_of(xs):
            s = sum(x["gm_spend"] for x in xs)
            return sum(x["gm_revenue"] for x in xs) / s if s else None
        r1, r0 = r_of(last), r_of(prev)
        if r1 is not None and r0 is not None and r0 > 0 and (r0 - r1) / r0 > ADS_ROAS_DROP_ALERT:
            rec.append({"level": "warning", "title": "ROAS GMV Max giảm mạnh so với 7 ngày trước",
                        "detail": f"ROAS 7 ngày gần nhất {r1:.2f} so với {r0:.2f} (giảm {(r0 - r1) / r0:.0%}). Cách tính: doanh thu / chi GMV Max theo từng cụm 7 ngày. "
                                  f"Đề xuất: kiểm tra sản phẩm và video đang chạy. Độ tin cậy: {conf}."})
    if wasted_days:
        rec.append({"level": "warning", "title": "Có ngày chi GMV Max nhưng không có doanh thu",
                    "detail": f"{wasted_days} ngày, tổng chi {wasted_spend:,.0f}đ. Cách tính: ngày có chi GMV Max > 0 và doanh thu GMV Max = 0. "
                              f"Đề xuất: kiểm tra trạng thái chiến dịch và sản phẩm trong các ngày này. Độ tin cậy: {_confidence(gm_days)}."})
    if total and b_spend / total >= ADS_BASIC_SHARE_WARN:
        rec.append({"level": "warning", "title": "Chi BASIC lớn nhưng không đo được doanh thu",
                    "detail": f"BASIC chiếm {b_spend / total:.0%} tổng chi ads ({b_spend:,.0f}đ). Cách tính: dữ liệu API đã lưu chỉ có chi, impressions, clicks cho BASIC, không có doanh thu. "
                              f"Đề xuất: đối chiếu mục tiêu của chiến dịch BASIC; cân nhắc chuyển sang GMV Max để đo được ROAS. Độ tin cậy: cao (số liệu chi thực tế)."})
    if imp >= ADS_MIN_IMPR and clk / imp < ADS_CTR_MIN:
        rec.append({"level": "warning", "title": "CTR BASIC thấp",
                    "detail": f"CTR {clk / imp:.2%} < {ADS_CTR_MIN:.0%} với {imp:,.0f} impressions. Cách tính: clicks / impressions của BASIC. "
                              f"Lưu ý: CTR chỉ phản ánh creative khi chiến dịch có mục tiêu click; chiến dịch xem video/tương tác thường có click rất ít. "
                              f"Đề xuất: kiểm tra mục tiêu chiến dịch trước khi sửa creative. Độ tin cậy: trung bình."})
    elif imp and imp < ADS_MIN_IMPR:
        rec.append({"level": "info", "title": "Chưa đủ impressions BASIC để đánh giá CTR",
                    "detail": f"{imp:,.0f} impressions < {ADS_MIN_IMPR:,}. Chưa đưa ra kết luận về CTR."})
    if not daily:
        rec.append({"level": "info", "title": "Chưa có dữ liệu ads trong kỳ", "detail": "Không có dòng ad_spend của TikTok trong khoảng ngày đã chọn."})
    return {"period": {"start": start, "end": end, "days": n_days}, "total_spend": _r(total), "channels": channels,
            "daily": daily, "recommendations": rec, "min_roas": min_roas}


MONITOR_CHANNELS = (("tiktok_gmvmax", "TikTok GMV Max", True), ("tiktok_basic", "TikTok BASIC", False))
MONITOR_WEEK_DROP = 0.25     # 7 ngày gần nhất giảm > 25% so với 7 ngày trước → cảnh báo
MONITOR_DAY_DROP = 0.5       # hôm qua < 50% trung bình 7 ngày trước → cảnh báo
MONITOR_STALE_DAYS = 2       # dữ liệu ads cũ hơn 2 ngày so với hôm nay → cảnh báo


def _ch_daily(ads: pl.DataFrame | None, start: date, end: date) -> dict[str, dict]:
    """Chi, doanh thu, impressions, clicks theo ngày cho TỪNG channel (không gộp). GMV Max lấy gmvmax_cost; BASIC = phần còn lại."""
    out: dict[str, dict] = {"tiktok_gmvmax": {}, "tiktok_basic": {}}
    if ads is None or ads.is_empty():
        return out
    a = ads.filter((pl.col("platform") == "tiktok") & pl.col("day").is_between(start, end))
    for r in a.iter_rows(named=True):
        day, amount = r["day"], r["amount"] or 0.0
        gm = r.get("gmvmax_cost") or 0.0
        g = out["tiktok_gmvmax"].setdefault(day, {"spend": 0.0, "revenue": 0.0, "impressions": 0.0, "clicks": 0.0})
        g["spend"] += gm
        if gm > 0:
            g["revenue"] += r.get("attributed_gmv") or 0.0
        b = out["tiktok_basic"].setdefault(day, {"spend": 0.0, "revenue": 0.0, "impressions": 0.0, "clicks": 0.0})
        b["spend"] += max(amount - gm, 0.0)
        b["impressions"] += r.get("impressions") or 0.0
        b["clicks"] += r.get("clicks") or 0.0
    return out


def _ch_metrics(days: list[dict], is_gm: bool) -> dict:
    spend = sum(x["spend"] for x in days)
    rev = sum(x["revenue"] for x in days)
    imp = sum(x["impressions"] for x in days)
    clk = sum(x["clicks"] for x in days)
    m = {"spend": _r(spend), "days": sum(1 for x in days if x["spend"] > 0), "impressions": _r(imp), "clicks": _r(clk),
         "ctr": _r(clk / imp, 4) if imp else None, "cpc": _r(spend / clk) if clk else None,
         "cpm": _r(spend / imp * 1000) if imp else None}
    if is_gm:
        m["revenue"] = _r(rev)
        m["roas"] = _r(rev / spend, 2) if spend > 0 else None
    return m


def ads_monitor(ads: pl.DataFrame | None, today: date, min_roas: float) -> dict:
    """So sánh 7 ngày gần nhất với 7 ngày trước đó và với target; phát hiện giảm bất thường (hôm qua so với 7 ngày trước).
    Mỗi channel đánh giá riêng. Chỉ dùng ngày đã đủ (đến hôm qua). Target: ROAS = min_roas; CTR = ADS_CTR_MIN."""
    y = today - timedelta(days=1)
    cur_r = (today - timedelta(days=7), y)
    prev_r = (today - timedelta(days=14), today - timedelta(days=8))
    base_r = (today - timedelta(days=8), today - timedelta(days=2))  # 7 ngày trước hôm qua
    daily = _ch_daily(ads, prev_r[0], y)

    def sl(d: dict, a: date, b: date) -> list[dict]:
        return [v for k, v in d.items() if a <= k <= b]

    channels, alerts = [], []
    for key, label, is_gm in MONITOR_CHANNELS:
        d = daily[key]
        cur, prev = _ch_metrics(sl(d, *cur_r), is_gm), _ch_metrics(sl(d, *prev_r), is_gm)
        yd = _ch_metrics(sl(d, y, y), is_gm)
        base_days = sl(d, *base_r)
        base = _ch_metrics(base_days, is_gm)
        base_imp_day = (base["impressions"] or 0) / 7
        cmp_keys = [("spend", "Chi", None)] + ([("revenue", "Doanh thu GMV Max", None), ("roas", "ROAS", min_roas)] if is_gm else
                    [("impressions", "Impressions", None), ("clicks", "Clicks", None), ("ctr", "CTR", ADS_CTR_MIN), ("cpc", "CPC", None)])
        compare = []
        for mk, ml, target in cmp_keys:
            c, p = cur.get(mk), prev.get(mk)
            change = (c - p) / p if (c is not None and p) else None
            status = None
            if target is not None and c is not None:
                if mk == "ctr" and ((cur["impressions"] or 0) < ADS_MIN_IMPR or not cur["clicks"]):
                    status = "chưa đủ dữ liệu"
                else:
                    status = "đạt" if c >= target else "dưới target"
            compare.append({"metric": mk, "label": ml, "current": c, "previous": p, "change": _r(change, 4) if change is not None else None,
                            "target": target, "status": status})
        channels.append({"channel": key, "label": label, "current": cur, "previous": prev, "yesterday": yd, "base": base,
                         "compare": compare})

        def add(k: str, level: str, title: str, detail: str, suggestion: str):
            alerts.append({"channel": key, "key": k, "level": level, "title": title, "detail": detail, "suggestion": suggestion})

        if cur["days"] == 0 and prev["days"] == 0:
            add("no_data", "info", f"{label}: chưa có dữ liệu 14 ngày gần nhất",
                f"Không có chi trong {prev_r[0]:%d/%m}–{cur_r[1]:%d/%m}. Cách tính: lọc ad_spend theo channel.",
                "Kiểm tra chiến dịch đã chạy hay chưa, hoặc dữ liệu đã được nhập/đồng bộ chưa.")
            continue
        if is_gm:
            if cur["roas"] is not None and prev["roas"] and (prev["roas"] - cur["roas"]) / prev["roas"] > MONITOR_WEEK_DROP:
                add("roas_week_drop", "warning", f"{label}: ROAS giảm mạnh so với tuần trước",
                    f"ROAS {cur['roas']:.2f} (7 ngày gần nhất) so với {prev['roas']:.2f} (7 ngày trước), giảm {(prev['roas'] - cur['roas']) / prev['roas']:.0%}. "
                    f"Cách tính: doanh thu GMV Max / chi GMV Max, mỗi cụm 7 ngày.",
                    "Rà sản phẩm/video đang chạy; giảm ngân sách nhóm chi nhiều nhưng doanh thu thấp.")
            if cur["roas"] is not None and cur["roas"] < min_roas:
                add("roas_below_target", "danger", f"{label}: ROAS dưới target",
                    f"ROAS 7 ngày {cur['roas']:.2f} < target {min_roas:g}. Cách tính: doanh thu / chi GMV Max, 7 ngày gần nhất.",
                    "Giảm ngân sách hoặc tắt nhóm ROI thấp cho tới khi ROAS đạt target.")
            if yd["spend"] > 0 and yd["roas"] is not None and base["roas"] and yd["roas"] < base["roas"] * MONITOR_DAY_DROP:
                add("roas_day_drop", "danger", f"{label}: ROAS hôm qua giảm đột ngột",
                    f"Hôm qua ROAS {yd['roas']:.2f} < 50% trung bình 7 ngày trước ({base['roas']:.2f}). Cách tính: doanh thu / chi theo ngày {y:%d/%m}.",
                    "Kiểm tra ngay chiến dịch và sản phẩm hôm qua; nếu lặp lại, giảm ngân sách.")
            if yd["spend"] > 0 and not yd.get("revenue"):
                add("spend_no_revenue_yday", "warning", f"{label}: hôm qua có chi nhưng không có doanh thu",
                    f"Ngày {y:%d/%m}: chi {yd['spend']:,.0f}đ, doanh thu 0. Cách tính: ngày có chi GMV Max > 0 và doanh thu = 0.",
                    "Kiểm tra trạng thái chiến dịch và sản phẩm trong ngày này.")
        else:
            has_clicks = bool(cur["clicks"]) and bool(prev["clicks"])  # BASIC có chiến dịch không trả clicks: không đánh giá CTR
            if has_clicks and cur["ctr"] is not None and prev["ctr"] and (cur["impressions"] or 0) >= ADS_MIN_IMPR and (prev["impressions"] or 0) >= ADS_MIN_IMPR \
                    and (prev["ctr"] - cur["ctr"]) / prev["ctr"] > MONITOR_WEEK_DROP:
                add("ctr_week_drop", "warning", f"{label}: CTR giảm so với tuần trước",
                    f"CTR {cur['ctr']:.2%} so với {prev['ctr']:.2%}, giảm {(prev['ctr'] - cur['ctr']) / prev['ctr']:.0%}. Cách tính: clicks / impressions, mỗi cụm 7 ngày.",
                    "Kiểm tra creative và mục tiêu chiến dịch; CTR chỉ là chỉ số chính khi chiến dịch có mục tiêu click.")
            if has_clicks and (cur["impressions"] or 0) >= ADS_MIN_IMPR and cur["ctr"] < ADS_CTR_MIN:
                add("ctr_below_target", "warning", f"{label}: CTR dưới target",
                    f"CTR 7 ngày {cur['ctr']:.2%} < target {ADS_CTR_MIN:.0%} với {cur['impressions']:,.0f} impressions. Cách tính: clicks / impressions.",
                    "Đối chiếu mục tiêu chiến dịch trước khi sửa creative.")
            if base_imp_day >= ADS_MIN_IMPR and yd["impressions"] is not None and yd["impressions"] < base_imp_day * MONITOR_DAY_DROP:
                add("impr_day_drop", "warning", f"{label}: lượt hiển thị hôm qua giảm đột ngột",
                    f"Hôm qua {yd['impressions']:,.0f} impressions < 50% trung bình 7 ngày trước ({base_imp_day:,.0f}/ngày), trong khi chi {yd['spend']:,.0f}đ. Cách tính: tổng impressions theo ngày.",
                    "Kiểm tra trạng thái chiến dịch, ngân sách hết sớm hoặc bị tạm dừng.")
            if has_clicks and base["ctr"] and yd["ctr"] is not None and (yd["impressions"] or 0) >= ADS_MIN_IMPR and yd["ctr"] < base["ctr"] * MONITOR_DAY_DROP:
                add("ctr_day_drop", "warning", f"{label}: CTR hôm qua giảm đột ngột",
                    f"Hôm qua CTR {yd['ctr']:.2%} < 50% trung bình 7 ngày trước ({base['ctr']:.2%}). Cách tính: clicks / impressions theo ngày.",
                    "Kiểm tra creative đang chạy hôm qua.")

    data_through = None
    if ads is not None and not ads.is_empty():
        data_through = ads.filter(pl.col("platform") == "tiktok")["day"].max()
    if data_through is None or (today - data_through).days > MONITOR_STALE_DAYS:
        alerts.append({"channel": "tiktok", "key": "stale", "level": "warning", "title": "Dữ liệu ads chưa được cập nhật",
                       "detail": f"Dữ liệu ads TikTok mới nhất: {data_through:%d/%m/%Y}" if data_through else "Chưa có dữ liệu ads TikTok.",
                       "suggestion": "Ads TikTok hiện lấy từ dữ liệu đã nhập/import, chưa tự kéo từ API. Nhập/import dữ liệu mới để cảnh báo chính xác."})
    return {"as_of": today, "data_through": data_through, "yesterday": y,
            "windows": {"current": [cur_r[0], cur_r[1]], "previous": [prev_r[0], prev_r[1]], "base": [base_r[0], base_r[1]]},
            "min_roas": min_roas, "channels": channels, "alerts": alerts}


AD_MIN_IMPR_CAMPAIGN = 1000   # BASIC: dưới mức này chưa đánh giá CTR/CVR (chưa đủ dữ liệu)


def _perf_metrics(spend, rev, orders, imp, clk, conv, views, v2, v6, is_gm: bool) -> dict:
    m = {"spend": _r(spend), "impressions": _r(imp), "clicks": _r(clk), "conversions": _r(conv),
         "ctr": _r(clk / imp, 4) if imp else None, "cpc": _r(spend / clk) if clk else None,
         "cpm": _r(spend / imp * 1000) if imp else None,
         "cvr": _r(conv / clk, 4) if clk else None, "cpa": _r(spend / conv) if conv else None,
         "video_views": _r(views), "hook_rate": _r(v2 / views, 4) if views else None,
         "hold_rate_6s": _r(v6 / views, 4) if views else None}
    if is_gm:
        m["revenue"] = _r(rev)
        m["orders"] = _r(orders)
        m["roas"] = _r(rev / spend, 2) if spend > 0 else None
    return m


def _perf_status(m: dict, is_gm: bool, min_roas: float) -> tuple[str, str]:
    """Trạng thái đơn giản, giải thích được. GMV Max: theo ROAS so với target. BASIC: theo CTR và chuyển đổi."""
    if is_gm:
        if m["spend"] and not m.get("roas"):
            return "lỗ", "chi có nhưng doanh thu = 0"
        if m.get("roas") is None:
            return "chưa đủ dữ liệu", "chưa có chi"
        if m["roas"] < min_roas:
            return "dưới target", f"ROAS {m['roas']:.2f} < {min_roas:g}"
        return "đạt", f"ROAS {m['roas']:.2f} ≥ {min_roas:g}"
    if (m["impressions"] or 0) < AD_MIN_IMPR_CAMPAIGN:
        return "chưa đủ dữ liệu", f"{(m['impressions'] or 0):,.0f} impressions < {AD_MIN_IMPR_CAMPAIGN:,}"
    if m["spend"] and not m["conversions"]:
        return "chưa chuyển đổi", "có chi nhưng 0 chuyển đổi"
    if m["ctr"] is not None and m["ctr"] < ADS_CTR_MIN:
        return "CTR thấp", f"CTR {m['ctr']:.2%} < {ADS_CTR_MIN:.0%}"
    return "ổn", "CTR và chuyển đổi trong ngưỡng"


def ad_breakdown(perf: pl.DataFrame | None, start: date, end: date, min_roas: float) -> dict:
    """Campaign → video (ad) theo từng channel, không gộp GMV Max với BASIC. Chỉ số tính từ ad_perf_daily."""
    channels = []
    for key, label, is_gm in (("gmvmax", "TikTok GMV Max", True), ("basic", "TikTok BASIC", False)):
        campaigns: dict[str, dict] = {}
        if perf is not None and not perf.is_empty():
            p = perf.filter((pl.col("channel") == key) & pl.col("day").is_between(start, end))
            for r in p.iter_rows(named=True):
                cid = r["campaign_id"]
                c = campaigns.setdefault(cid, {"campaign_id": cid, "name": r["campaign_name"] or cid, "ads": {}, "acc": {}})
                aid = r["ad_id"] or ""
                for bucket in (c["acc"], c["ads"].setdefault(aid, {"ad_id": aid, "name": r["ad_name"] or (aid or "(theo campaign)"), "acc": {}})["acc"]):
                    for k in ("spend", "revenue", "orders", "impressions", "clicks", "conversions", "video_views", "video_2s", "video_6s"):
                        bucket[k] = bucket.get(k, 0.0) + float(r.get(k) or 0.0)
        rows = []
        for c in campaigns.values():
            a = c["acc"]
            crow = {"campaign_id": c["campaign_id"], "name": c["name"], **_perf_metrics(
                a.get("spend", 0), a.get("revenue", 0), a.get("orders", 0), a.get("impressions", 0), a.get("clicks", 0),
                a.get("conversions", 0), a.get("video_views", 0), a.get("video_2s", 0), a.get("video_6s", 0), is_gm)}
            crow["status"], crow["status_detail"] = _perf_status(crow, is_gm, min_roas)
            videos = []
            for ad in c["ads"].values():
                if not ad["ad_id"]:
                    continue
                v = ad["acc"]
                vrow = {"ad_id": ad["ad_id"], "name": ad["name"], **_perf_metrics(
                    v.get("spend", 0), v.get("revenue", 0), v.get("orders", 0), v.get("impressions", 0), v.get("clicks", 0),
                    v.get("conversions", 0), v.get("video_views", 0), v.get("video_2s", 0), v.get("video_6s", 0), is_gm)}
                vrow["status"], vrow["status_detail"] = _perf_status(vrow, is_gm, min_roas)
                videos.append(vrow)
            crow["videos"] = sorted(videos, key=lambda x: -(x["spend"] or 0))
            rows.append(crow)
        rows.sort(key=lambda x: -(x["spend"] or 0))
        channels.append({"channel": key, "label": label, "campaigns": rows, "total_spend": _r(sum(x["spend"] or 0 for x in rows))})
    return {"period": {"start": start, "end": end}, "min_roas": min_roas, "channels": channels}


GMV_MIN_SPEND_VIDEO = 20_000  # dưới mức này video chưa đủ dữ liệu để đánh giá ROI (theo quy tắc skill GMV Max)


def gmvmax_video_rows(v: pl.DataFrame | None, min_roas: float) -> dict[str, list[dict]]:
    """Video GMV Max theo campaign. Mọi chỉ số là trường API trả về (ROI, chi, đơn, doanh thu, tỷ lệ xem/click);
    tỷ lệ API trả theo % nên được chia 100 ở connector. Chỉ giữ dòng content_type = VIDEO (bỏ thẻ sản phẩm)."""
    out: dict[str, list[dict]] = {}
    if v is None or v.is_empty():
        return out
    for r in v.iter_rows(named=True):
        if r["content_type"] != "VIDEO":
            continue
        cost, rev, roi = r["cost"] or 0.0, r["gross_revenue"] or 0.0, r["roi"]
        if cost < GMV_MIN_SPEND_VIDEO:
            status, detail = "chưa đủ dữ liệu", f"chi {cost:,.0f}đ < {GMV_MIN_SPEND_VIDEO:,}đ"
        elif rev <= 0:
            status, detail = "lỗ", "chi có nhưng doanh thu = 0"
        elif roi is not None and roi < min_roas:
            status, detail = "dưới target", f"ROI {roi:.2f} < {min_roas:g}"
        else:
            status, detail = "đạt", f"ROI {roi:.2f} ≥ {min_roas:g}" if roi is not None else "đạt"
        out.setdefault(r["campaign_id"], []).append({
            "ad_id": r["item_id"], "name": r["title"] or f"(video {r['item_id']})", "creator": r["creator"] or "",
            "delivery": r["delivery_status"] or "", "spend": _r(cost), "revenue": _r(rev), "orders": _r(r["orders"]),
            "roas": _r(roi, 2), "cost_per_order": _r(r["cost_per_order"]),
            "impressions": _r(r["product_impressions"]), "clicks": _r(r["product_clicks"]),
            "click_rate": _r(r["product_click_rate"], 4), "ad_click_rate": _r(r["ad_click_rate"], 4),
            "conv_rate": _r(r["ad_conversion_rate"], 4), "view_2s": _r(r["view_2s_rate"], 4),
            "view_6s": _r(r["view_6s_rate"], 4), "view_p100": _r(r["view_p100_rate"], 4),
            "status": status, "status_detail": detail})
    for vs in out.values():
        vs.sort(key=lambda x: -(x["spend"] or 0))
    return out


CHANGE_BEFORE_DAYS = 7   # cửa sổ trước: 7 ngày trước ngày điều chỉnh
CHANGE_AFTER_DAYS = 7    # cửa sổ sau: ngày điều chỉnh và 6 ngày sau
CHANGE_MIN_AFTER_DAYS = 5  # dưới 5 ngày sau điều chỉnh: chưa kết luận (thuật toán TikTok còn học)


def video_before_after(df: pl.DataFrame | None, change_day: date, today: date) -> dict:
    """So ROI theo video trước và sau một ngày điều chỉnh. ROI gộp = tổng doanh thu / tổng chi (không lấy trung bình ROI).
    df: gmvmax_video_daily (day, campaign_id, item_id, title, cost, gross_revenue, orders)."""
    b0, b1 = change_day - timedelta(days=CHANGE_BEFORE_DAYS), change_day - timedelta(days=1)
    a0, a1 = change_day, change_day + timedelta(days=CHANGE_AFTER_DAYS - 1)
    after_end = min(a1, today - timedelta(days=1))  # ngày đã đủ dữ liệu
    after_days = max(0, (after_end - a0).days + 1)
    ready = after_days >= CHANGE_MIN_AFTER_DAYS
    acc: dict[str, dict] = {}
    if df is not None and not df.is_empty():
        for r in df.iter_rows(named=True):
            d = r["day"]
            side = "before" if b0 <= d <= b1 else "after" if a0 <= d <= a1 else None
            if side is None:
                continue
            v = acc.setdefault(r["item_id"], {"item_id": r["item_id"], "title": "", "campaign_id": r["campaign_id"],
                                              "before": {"cost": 0.0, "revenue": 0.0, "orders": 0.0},
                                              "after": {"cost": 0.0, "revenue": 0.0, "orders": 0.0}})
            v["title"] = v["title"] or r.get("title") or ""
            for k, src in (("cost", "cost"), ("revenue", "gross_revenue"), ("orders", "orders")):
                v[side][k] += float(r.get(src) or 0.0)

    def roi(x):
        return x["revenue"] / x["cost"] if x["cost"] > 0 else None

    rows = []
    for v in acc.values():
        bf, af = v["before"], v["after"]
        rb, ra = roi(bf), roi(af)
        if not ready:
            status = "chưa đủ ngày sau điều chỉnh"
        elif bf["cost"] < GMV_MIN_SPEND_VIDEO or af["cost"] < GMV_MIN_SPEND_VIDEO:
            status = "mẫu nhỏ"
        elif rb is None or ra is None:
            status = "chưa đủ dữ liệu"
        else:
            status = "cải thiện" if ra > rb else "xấu đi" if ra < rb else "không đổi"
        rows.append({"item_id": v["item_id"], "campaign_id": v["campaign_id"], "name": v["title"] or f"(video {v['item_id']})",
                     "before_spend": _r(bf["cost"]), "before_revenue": _r(bf["revenue"]), "before_orders": _r(bf["orders"]),
                     "before_roi": _r(rb, 2) if rb is not None else None,
                     "after_spend": _r(af["cost"]), "after_revenue": _r(af["revenue"]), "after_orders": _r(af["orders"]),
                     "after_roi": _r(ra, 2) if ra is not None else None,
                     "roi_change": _r(ra - rb, 2) if (ra is not None and rb is not None) else None,
                     "status": status})
    rows.sort(key=lambda x: -((x["before_spend"] or 0) + (x["after_spend"] or 0)))
    return {"change_day": change_day, "before_window": [b0, b1], "after_window": [a0, after_end],
            "after_days": after_days, "min_after_days": CHANGE_MIN_AFTER_DAYS, "ready": ready, "videos": rows}


def overview(f: pl.DataFrame, start: date, end: date, ads: pl.DataFrame | None = None,
             traffic: pl.DataFrame | None = None) -> dict:
    """GMV (headline, ROAS, biểu đồ, theo sàn): Shop Performance theo ngày, ngày chưa công bố tạm tính theo đơn.
    Đơn, lợi nhuận, AOV, SKU vẫn tính từ đơn."""
    pstart, pend = prev_period(start, end)
    cur, prev = _window(f, start, end), _window(f, pstart, pend)

    def kpis_for(df, a, b, platform=None):
        k = _kpis(df)
        g, src = _gmv_source(gmv_by_day(f, traffic, a, b, platform))
        k["gmv"], k["gmv_source"] = _r(g), src
        return k

    k = _with_ads(kpis_for(cur, start, end), ads, start, end)
    pk = _with_ads(kpis_for(prev, pstart, pend), ads, pstart, pend)
    series_all = gmv_by_day(f, traffic, start, end)
    series = (series_all.pivot(on="platform", index="day", values="gmv").fill_null(0).sort("day")
              if not series_all.is_empty() else pl.DataFrame())
    platforms = []
    for p in sorted(cur["platform"].unique().to_list()) if not cur.is_empty() else []:
        pk_cur = kpis_for(cur.filter(pl.col("platform") == p), start, end, p)
        pk_prev = kpis_for(prev.filter(pl.col("platform") == p), pstart, pend, p)
        platforms.append({"platform": p, **pk_cur, "gmv_growth": _pct(pk_cur["gmv"], pk_prev["gmv"])})
    return {
        "period": {"start": start, "end": end, "days": (end - start).days + 1, "prev_start": pstart, "prev_end": pend},
        "kpis": k, "prev": pk,
        "growth": {key: _pct(k[key], pk[key]) for key in ("gmv", "net_revenue", "profit", "net_profit", "orders", "aov", "ads")},
        "daily": to_records(series), "platforms": platforms,
        "roas_daily": _roas_daily(series_all, ads, start, end),
    }


# ----------------------------------------------------------------------------- tổng quan: khách, phễu, ads kênh
def _ratio(a, b, nd=4):
    return _r(a / b, nd) if b else None


def dashboard_extra(orders: pl.DataFrame, traffic: pl.DataFrame | None, ads: pl.DataFrame | None,
                    start: date, end: date, prev_start: date, prev_end: date, tz: str,
                    gmv: float, ads_total: float) -> dict:
    """Số liệu bổ sung cho Tổng quan. Mỗi nhóm chỉ trả khi có dữ liệu thật, không thì None/[] (UI bỏ qua):
    - customers: khách mới = buyer có đơn đầu tiên (toàn lịch sử đã đồng bộ) nằm trong kỳ; còn lại là quay lại.
      Đơn hợp lệ = có buyer_id, không huỷ/hoàn.
    - funnel / traffic_sources: shop funnel TikTok (traffic_daily): CVR = buyers / visitors.
    - ads_channels: chi tiêu theo sàn + CTR = clicks/impressions, CPC = chi tiêu/clicks, CPM = chi tiêu/impressions × 1000.
    - cac = ads / khách mới; acos = ads / GMV (ads trong ad_spend, cùng nguồn với KPI ads).
    - ads_daily: chi tiêu ads theo ngày và theo sàn.
    """
    out: dict = {}
    # ---- khách mới vs quay lại
    o = orders.with_columns(pl.col("created_at").dt.convert_time_zone(tz).dt.date().alias("_day"))
    valid = o.filter(pl.col("buyer_id").is_not_null() & (pl.col("buyer_id") != "")
                     & ~pl.col("status").is_in(["CANCELLED", "RETURNED"]))
    first = valid.group_by("platform", "buyer_id").agg(first_day=pl.col("_day").min())

    def cust(a: date, b: date):
        w = valid.filter(pl.col("_day").is_between(a, b)).join(first, on=["platform", "buyer_id"], how="left")
        c = w.group_by("platform", "buyer_id").agg(new=pl.col("first_day").first() >= a,
                                                  orders=pl.col("order_id").n_unique())
        new = c.filter(pl.col("new"))
        ret = c.filter(~pl.col("new"))
        return {"buyers": c.height, "new": new.height, "returning": ret.height,
                "new_orders": int(new["orders"].sum() or 0), "returning_orders": int(ret["orders"].sum() or 0)}

    cur_c, prev_c = cust(start, end), cust(prev_start, prev_end)
    # Khách mới cần lịch sử đơn phủ tới trước kỳ so sánh; nếu không thì ẩn phân loại (không đoán)
    history_ok = valid.height > 0 and first["first_day"].min() <= prev_start
    if not history_ok:
        cur_c = {**cur_c, "new": None, "returning": None, "new_orders": None, "returning_orders": None}
    if cur_c["buyers"]:
        out["customers"] = {**cur_c, "buyers_prev": prev_c["buyers"], "buyers_growth": _pct(cur_c["buyers"], prev_c["buyers"])}
        out["customer_types"] = [] if not history_ok else [
            {"type": "Khách mới", "customers": cur_c["new"], "orders": cur_c["new_orders"], "share": _ratio(cur_c["new"], cur_c["buyers"], 4)},
            {"type": "Quay lại", "customers": cur_c["returning"], "orders": cur_c["returning_orders"], "share": _ratio(cur_c["returning"], cur_c["buyers"], 4)},
        ]
    else:
        out["customers"], out["customer_types"] = None, []
    out["cac"] = _r(ads_total / cur_c["new"]) if history_ok and cur_c["new"] and ads_total else None
    out["acos"] = _ratio(ads_total, gmv) if gmv and ads_total else None

    # ---- phễu & nguồn traffic (TikTok shop funnel)
    if traffic is not None and not traffic.is_empty():
        t = traffic.filter(pl.col("day").is_between(start, end))
        tp = traffic.filter(pl.col("day").is_between(prev_start, prev_end))
    else:
        t = tp = pl.DataFrame(schema={"source": pl.String, "impressions": pl.Float64, "page_views": pl.Float64,
                                      "visitors": pl.Float64, "buyers": pl.Float64, "gmv": pl.Float64, "day": pl.Date})
    visitors = float(t["visitors"].sum() or 0)
    if visitors > 0:
        imp, pv, buy = (float(t[c].sum() or 0) for c in ("impressions", "page_views", "buyers"))
        buy = buy if buy > 0 else None  # nguồn không trả buyers (toàn 0) → không tính được CVR, ẩn bước này
        out["funnel"] = {"impressions": _r(imp), "page_views": _r(pv), "visitors": _r(visitors),
                         "buyers": _r(buy) if buy is not None else None,
                         "cvr": _ratio(buy, visitors) if buy is not None else None,
                         "visitors_growth": _pct(visitors, float(tp["visitors"].sum() or 0))}
        src = t.group_by("source").agg(impressions=pl.col("impressions").sum(), visitors=pl.col("visitors").sum(),
                                       buyers=pl.col("buyers").sum(), gmv=pl.col("gmv").sum()).sort("visitors", descending=True)
        out["traffic_sources"] = [{"source": r["source"], "impressions": _r(r["impressions"]), "visitors": _r(r["visitors"]),
                                   "buyers": _r(r["buyers"]) if r["buyers"] else None,
                                   "cvr": _ratio(r["buyers"], r["visitors"]) if r["buyers"] else None, "gmv": _r(r["gmv"])}
                                  for r in src.to_dicts()]
    else:
        out["funnel"], out["traffic_sources"] = None, []

    # ---- ads theo sàn (CTR/CPC/CPM chỉ khi có clicks/impressions)
    if ads is not None and not ads.is_empty():
        def by_plat(a: date, b: date) -> dict:
            x = ads.filter(pl.col("day").is_between(a, b)).group_by("platform").agg(
                spend=pl.col("amount").sum(), n=pl.len(), clicks=pl.col("clicks").sum(), clicks_n=pl.col("clicks").count(),
                impr=pl.col("impressions").sum(), impr_n=pl.col("impressions").count())
            return {r["platform"]: r for r in x.to_dicts()}
        cur, prev = by_plat(start, end), by_plat(prev_start, prev_end)
        rows = []
        for p in sorted(cur):
            r = cur[p]
            spend = float(r["spend"] or 0)
            # chỉ tin clicks/impressions khi đủ cho mọi ngày có chi tiêu (thiếu ngày → không tính CTR/CPC/CPM)
            clicks = float(r["clicks"]) if r["clicks_n"] == r["n"] and r["clicks"] else None
            impr = float(r["impr"]) if r["impr_n"] == r["n"] and r["impr"] else None
            rows.append({"platform": p, "spend": _r(spend), "spend_growth": _pct(spend, float(prev.get(p, {}).get("spend") or 0)),
                         "clicks": _r(clicks) if clicks is not None else None,
                         "impressions": _r(impr) if impr is not None else None,
                         "ctr": _ratio(clicks, impr) if clicks is not None and impr else None,
                         "cpc": _r(spend / clicks, 2) if clicks else None,
                         "cpm": _r(spend / impr * 1000, 2) if impr else None})
        out["ads_channels"] = rows
        x = ads.filter(pl.col("day").is_between(start, end)).group_by("day", "platform").agg(amount=pl.col("amount").sum())
        if x.is_empty():
            out["ads_daily"] = []
        else:
            pv = x.pivot(on="platform", index="day", values="amount").fill_null(0).sort("day")
            plats = [c for c in pv.columns if c != "day"]
            out["ads_daily"] = to_records(pv.with_columns(total=pl.sum_horizontal(plats)))
    else:
        out["ads_channels"], out["ads_daily"] = [], []
    return out


# ----------------------------------------------------------------------------- products
def product_performance(f: pl.DataFrame, start: date, end: date) -> list[dict]:
    days = (end - start).days + 1
    cur = _window(f, start, end)
    prev = _window(f, *prev_period(start, end))
    if cur.is_empty():
        return []
    agg = cur.group_by("sku").agg(
        pl.col("product_name").first().alias("name"),
        *[pl.col(c).sum() for c in _SUMS], pl.col("qty").sum(),
        pl.col("okey").filter(~pl.col("is_cancelled")).n_unique().alias("orders"),
        pl.len().alias("lines"), pl.col("is_cancelled").sum().alias("cancelled"),
        pl.col("is_returned").sum().alias("returned"),
        pl.col("cost_price").first().is_null().alias("missing_cost"),
    )
    pagg = prev.group_by("sku").agg(pl.col("gmv").sum().alias("prev_gmv"), pl.col("qty").sum().alias("prev_qty"))
    by_pf = cur.group_by("sku", "platform").agg(pl.col("gmv").sum()).pivot(on="platform", index="sku", values="gmv")
    by_pf = by_pf.rename({c: f"gmv_{c}" for c in by_pf.columns if c != "sku"})
    total_gmv = agg["gmv"].sum() or 1.0
    df = (
        agg.join(pagg, on="sku", how="left").join(by_pf, on="sku", how="left")
        .with_columns(
            margin=pl.when(pl.col("net_revenue") > 0).then(pl.col("profit") / pl.col("net_revenue")).otherwise(None),
            avg_price=pl.when(pl.col("qty") > 0).then(pl.col("gmv") / pl.col("qty")).otherwise(None),
            cancel_rate=pl.col("cancelled") / pl.col("lines"),
            return_rate=pl.col("returned") / (pl.col("lines") - pl.col("cancelled")).clip(lower_bound=1),
            growth=pl.when(pl.col("prev_gmv") > 0)
            .then(pl.col("gmv") / pl.col("prev_gmv") - 1).otherwise(None),
            gmv_share=pl.col("gmv") / total_gmv,
            units_per_day=pl.col("qty") / days,
        )
        .sort("net_revenue", descending=True)
        .with_columns(cum_share=pl.col("net_revenue").cum_sum() / pl.col("net_revenue").sum())
        .with_columns(abc=pl.when(pl.col("cum_share") - pl.col("net_revenue") / pl.col("net_revenue").sum() < 0.8)
                      .then(pl.lit("A")).when(pl.col("cum_share") <= 0.95).then(pl.lit("B")).otherwise(pl.lit("C")))
    )
    g_med = df["growth"].median() or 0.0
    s_med = df["gmv_share"].median() or 0.0
    df = df.with_columns(bcg=pl.when(pl.col("gmv_share") >= s_med)
                         .then(pl.when(pl.col("growth").fill_null(0) >= g_med).then(pl.lit("Star")).otherwise(pl.lit("Cash cow")))
                         .otherwise(pl.when(pl.col("growth").fill_null(0) >= g_med).then(pl.lit("Question mark")).otherwise(pl.lit("Dog"))))
    out = df.drop("lines").to_dicts()
    for row in out:
        for k, v in row.items():
            if isinstance(v, float):
                row[k] = round(v, 4) if abs(v) < 10 else round(v)
    return out


# ----------------------------------------------------------------------------- P&L
def pnl(f: pl.DataFrame, ads: pl.DataFrame, start: date, end: date, period: str) -> dict:
    every = {"day": "1d", "week": "1w", "month": "1mo"}[period]
    cur = _window(f, start, end).with_columns(
        pl.col("day").dt.truncate(every).alias("period"))
    a = ads.filter(pl.col("day").is_between(start, end)).with_columns(
        pl.col("day").dt.truncate(every).alias("period"))
    def build(keys):
        base = cur.group_by(keys).agg([pl.col(c).sum() for c in _SUMS])
        ad = a.group_by(keys).agg(pl.col("amount").sum().alias("ads")) if not a.is_empty() else None
        if ad is not None:
            base = base.join(ad, on=keys, how="left")
        else:
            base = base.with_columns(ads=pl.lit(0.0))
        return (base.with_columns(pl.col("ads").fill_null(0.0))
                .with_columns(platform_fees=pl.col("commission") + pl.col("transaction") + pl.col("service"),
                              gross_profit=pl.col("net_revenue") - pl.col("cogs"),
                              net_profit=pl.col("profit") - pl.col("ads"))
                .with_columns(margin=pl.when(pl.col("net_revenue") > 0)
                              .then(pl.col("net_profit") / pl.col("net_revenue")).otherwise(None))
                .sort(keys))
    rows = build(["period"])
    by_pf = build(["period", "platform"]) if not cur.is_empty() else pl.DataFrame()
    totals = build(["platform"]) if not cur.is_empty() else pl.DataFrame()
    rnd = lambda df: [{k: (round(v, 4) if isinstance(v, float) and abs(v) < 10 else round(v) if isinstance(v, float) else v)
                       for k, v in r.items()} for r in df.to_dicts()]
    return {"rows": rnd(rows), "by_platform": rnd(by_pf), "platform_totals": rnd(totals)}


# ----------------------------------------------------------------------------- cash flow
def cashflow(orders: pl.DataFrame, settlements: pl.DataFrame, now: datetime, tz: str,
             start: date, end: date, grace_days: int = 3, tolerance_pct: float = 1.0) -> dict:
    days = (end - start).days + 1
    o = orders.filter(pl.col("created_at").dt.convert_time_zone(tz).dt.date().is_between(start, end))
    s = settlements.select("platform", "order_id", "amount", "settled_at")
    j = o.join(s, on=["platform", "order_id"], how="left")
    settled = j.filter(pl.col("amount").is_not_null())
    # average days from delivery to settlement per platform (positive settlements only)
    lag = (settled.filter((pl.col("amount") > 0) & pl.col("delivered_at").is_not_null())
           .with_columns(lag=(pl.col("settled_at") - pl.col("delivered_at")).dt.total_hours() / 24)
           .group_by("platform").agg(pl.col("lag").mean().alias("avg_settle_days")))
    ship_lag = (o.filter(pl.col("delivered_at").is_not_null())
                .with_columns(sl=(pl.col("delivered_at") - pl.col("created_at")).dt.total_hours() / 24)
                .group_by("platform").agg(pl.col("sl").mean().alias("avg_delivery_days")))
    lags = lag.join(ship_lag, on="platform", how="full", coalesce=True).fill_null(7.0)

    def bucket(df, col="escrow_amount"):
        return df.group_by("platform").agg(pl.col(col).sum().alias("amount"), pl.len().alias("orders"))

    pending = j.filter(pl.col("amount").is_null() & pl.col("status").is_in(DONE))
    transit = j.filter(pl.col("amount").is_null() & pl.col("status").is_in(OPEN))
    cancelled = j.filter(pl.col("status") == "CANCELLED")
    returned = j.filter(pl.col("status") == "RETURNED")
    buckets = {
        "settled": bucket(settled, "amount"),
        "pending_settlement": bucket(pending),
        "in_transit": bucket(transit),
        "returned_loss": bucket(returned.with_columns(loss=pl.col("amount").fill_null(0.0)), "loss"),
        "cancelled_gmv": bucket(cancelled, "gross_amount"),
    }
    summary = {}
    for name, df in buckets.items():
        summary[name] = {"total": _r(df["amount"].sum()), "orders": int(df["orders"].sum()),
                         "by_platform": {r["platform"]: _r(r["amount"]) for r in df.to_dicts()}}

    # projected inflow: expected settle date for every unsettled non-cancelled order
    exp = (pl.concat([pending, transit]).join(lags, on="platform", how="left")
           .with_columns(expected=pl.when(pl.col("delivered_at").is_not_null())
                         .then(pl.col("delivered_at") + pl.duration(hours=pl.col("avg_settle_days") * 24))
                         .otherwise(pl.col("created_at")
                                    + pl.duration(hours=(pl.col("avg_delivery_days") + pl.col("avg_settle_days")) * 24))))
    overdue = exp.filter(pl.col("expected") < now - timedelta(days=grace_days))
    upcoming = (exp.filter(pl.col("expected") >= now - timedelta(days=grace_days))
                .with_columns(day=pl.col("expected").dt.convert_time_zone(tz).dt.date())
                .group_by("day", "platform").agg(pl.col("escrow_amount").sum())
                .pivot(on="platform", index="day", values="escrow_amount").fill_null(0).sort("day")
                ) if not exp.is_empty() else pl.DataFrame()
    actual = (settlements.with_columns(day=pl.col("settled_at").dt.convert_time_zone(tz).dt.date())
              .filter(pl.col("day").is_between(start, end))
              .group_by("day", "platform").agg(pl.col("amount").sum())
              .pivot(on="platform", index="day", values="amount").fill_null(0).sort("day")
              ) if not settlements.is_empty() else pl.DataFrame()
    mismatch = (settled.filter(pl.col("status").is_in(DONE))
                .with_columns(diff=pl.col("amount") - pl.col("escrow_amount"))
                .filter(pl.col("diff").abs() > pl.max_horizontal(pl.lit(1000.0), pl.col("escrow_amount").abs() * tolerance_pct / 100))
                .sort("diff").select("platform", "order_id", "escrow_amount", "amount", "diff", "settled_at"))
    return {
        "window_days": days, "start": start, "end": end, "summary": summary,
        "settle_lag": [{k: (_r(v, 1) if isinstance(v, float) else v) for k, v in r.items()} for r in lags.to_dicts()],
        "projected_daily": to_records(upcoming), "actual_daily": to_records(actual),
        "overdue": {"orders": overdue.height, "amount": _r(overdue["escrow_amount"].sum()),
                    "items": overdue.sort("expected").head(50)
                    .select("platform", "order_id", "status", "escrow_amount", "expected").to_dicts()},
        "mismatches": {"orders": mismatch.height, "amount": _r(mismatch["diff"].sum()),
                       "items": mismatch.head(50).to_dicts()},
    }


# ----------------------------------------------------------------------------- RFM
SEGMENTS = [  # (name, rule on r,f scores) evaluated in order
    ("Champions", lambda r, f: (r >= 4) & (f >= 4)),
    ("Loyal", lambda r, f: f >= 4),
    ("New", lambda r, f: (r >= 4) & (f <= 2)),
    ("Promising", lambda r, f: r >= 3),
    ("At risk", lambda r, f: (r <= 2) & (f >= 3)),
    ("Hibernating", lambda r, f: pl.lit(True)),
]


def rfm(orders: pl.DataFrame, now: datetime, tz: str, start: date, end: date) -> dict:
    o = orders.filter(pl.col("created_at").dt.convert_time_zone(tz).dt.date().is_between(start, end)
                      & pl.col("buyer_id").is_not_null()
                      & (pl.col("buyer_id") != "") & ~pl.col("status").is_in(["CANCELLED", "RETURNED"]))
    if o.is_empty():
        return {"segments": [], "customers": 0}
    c = o.group_by("platform", "buyer_id").agg(
        recency=(pl.lit(now) - pl.col("created_at").max()).dt.total_days(),
        frequency=pl.len(), monetary=(pl.col("gross_amount") - pl.col("seller_discount")).sum())
    n = c.height
    score = lambda col, desc=False: ((pl.col(col).rank("average", descending=desc) / n * 5).ceil().clip(1, 5)).cast(pl.Int8)
    c = c.with_columns(r=score("recency", desc=True), f=score("frequency"), m=score("monetary"))
    expr = pl.lit("Hibernating")
    for name, rule in reversed(SEGMENTS):
        expr = pl.when(rule(pl.col("r"), pl.col("f"))).then(pl.lit(name)).otherwise(expr)
    c = c.with_columns(segment=expr)
    seg = (c.group_by("segment").agg(customers=pl.len(), revenue=pl.col("monetary").sum(),
                                     avg_orders=pl.col("frequency").mean(), avg_recency=pl.col("recency").mean())
           .sort("revenue", descending=True))
    repeat = c.filter(pl.col("frequency") > 1).height / n
    return {"customers": n, "repeat_rate": _r(repeat, 4),
            "segments": [{k: (_r(v, 2) if isinstance(v, float) else v) for k, v in r.items()} for r in seg.to_dicts()]}


# ----------------------------------------------------------------------------- insights
def fmt_vnd(x: float) -> str:
    return f"{x:,.0f}đ".replace(",", ".")


def insights(f: pl.DataFrame, products: list[dict], cash: dict, forecast_summary: dict | None,
             today: date, low_margin: float = 0.08, high_return: float = 0.06) -> list[dict]:
    out: list[dict] = []
    add = lambda level, title, detail: out.append({"level": level, "title": title, "detail": detail})

    for p in products:
        if p["margin"] is not None and p["margin"] < 0 and p["gmv_share"] > 0.01:
            add("danger", f"{p['sku']} đang bán lỗ",
                f"{p['name']}: biên lợi nhuận {p['margin']:.0%} sau phí sàn + giá vốn "
                f"(lỗ {fmt_vnd(-p['profit'])}). Cân nhắc tăng giá, gộp combo hoặc giảm voucher.")
        elif p["margin"] is not None and p["margin"] < low_margin and p["abc"] == "A":
            add("warning", f"{p['sku']} doanh thu lớn nhưng biên mỏng",
                f"Nhóm A nhưng biên chỉ {p['margin']:.0%}. Rà soát phí vận chuyển shop chịu và voucher.")
        if p["growth"] is not None and p["growth"] > 0.3 and p["gmv_share"] > 0.03:
            add("success", f"{p['sku']} tăng trưởng mạnh +{p['growth']:.0%}",
                f"{p['name']} đang tăng tốc, đảm bảo tồn kho ~{p['units_per_day'] * 30:.0f} sp/30 ngày.")
        if p["growth"] is not None and p["growth"] < -0.3 and p["abc"] in ("A", "B"):
            add("warning", f"{p['sku']} giảm {p['growth']:.0%}",
                f"{p['name']} sụt mạnh so với kỳ trước — kiểm tra giá đối thủ, đánh giá, quảng cáo.")
        if p["return_rate"] > high_return:
            add("warning", f"{p['sku']} tỷ lệ hoàn cao {p['return_rate']:.0%}",
                "Kiểm tra mô tả sản phẩm, đóng gói và phản hồi khách hàng.")
    missing = [p["sku"] for p in products if p.get("missing_cost")]
    if missing:
        add("info", f"{len(missing)} SKU chưa có giá vốn", "Nhập giá vốn ở trang Cài đặt để lời/lỗ chính xác: "
            + ", ".join(missing[:10]))

    # return rate by platform: last 14d vs previous 14d
    for pf in f["platform"].unique().to_list() if not f.is_empty() else []:
        g = f.filter(pl.col("platform") == pf)
        cur = _kpis(_window(g, today - timedelta(days=13), today))["return_rate"]
        prev = _kpis(_window(g, today - timedelta(days=27), today - timedelta(days=14)))["return_rate"]
        if prev and cur > prev * 1.5 and cur > 0.03:
            add("warning", f"Tỷ lệ hoàn trên {pf} tăng {cur / prev:.1f}x",
                f"14 ngày gần nhất {cur:.1%} so với {prev:.1%} kỳ trước.")

    if cash["overdue"]["orders"]:
        add("danger", f"{cash['overdue']['orders']} đơn quá hạn chưa về ví",
            f"Tổng {fmt_vnd(cash['overdue']['amount'])} đã giao nhưng quá hạn đối soát — liên hệ sàn.")
    if cash["mismatches"]["orders"]:
        add("warning", f"{cash['mismatches']['orders']} đơn tiền về lệch so với dự kiến",
            f"Chênh lệch {fmt_vnd(cash['mismatches']['amount'])} — kiểm tra phí phát sinh/phạt.")
    if forecast_summary:
        ch = forecast_summary.get("change_next7")
        if ch is not None:
            lvl = "success" if ch > 0.05 else "warning" if ch < -0.05 else "info"
            add(lvl, f"Dự báo 7 ngày tới {ch:+.0%} so với 7 ngày qua",
                f"Doanh số dự kiến {fmt_vnd(forecast_summary['next7'])}.")
    order = {"danger": 0, "warning": 1, "success": 2, "info": 3}
    return sorted(out, key=lambda x: order[x["level"]])
