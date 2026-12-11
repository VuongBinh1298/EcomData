"""Demand / revenue forecasting with statsforecast (AutoETS weekly season, Croston for sparse SKUs)."""
from __future__ import annotations

import os
from datetime import date, timedelta

os.environ.setdefault("NIXTLA_ID_AS_COL", "1")

import pandas as pd
import polars as pl
from statsforecast import StatsForecast
from statsforecast.models import AutoETS, CrostonOptimized

HISTORY = 120


def _complete(df: pl.DataFrame, end: date) -> pd.DataFrame:
    """Fill missing days with 0 for each unique_id."""
    start = end - timedelta(days=HISTORY - 1)
    days = pl.DataFrame({"ds": pl.date_range(start, end, "1d", eager=True)})
    ids = df.select("unique_id").unique()
    full = ids.join(days, how="cross").join(df, on=["unique_id", "ds"], how="left").with_columns(pl.col("y").fill_null(0.0))
    pdf = full.to_pandas()
    pdf["ds"] = pd.to_datetime(pdf["ds"])
    return pdf


def _run(pdf: pd.DataFrame, h: int) -> pd.DataFrame:
    if pdf.empty:
        return pd.DataFrame()
    sparse_share = pdf.groupby("unique_id")["y"].apply(lambda s: (s == 0).mean())
    sparse_ids = set(sparse_share[sparse_share > 0.4].index)
    frames = []
    dense = pdf[~pdf.unique_id.isin(sparse_ids)]
    if not dense.empty:
        fc = StatsForecast(models=[AutoETS(season_length=7)], freq="D", n_jobs=1).forecast(df=dense, h=h, level=[80])
        frames.append(fc.rename(columns={"AutoETS": "yhat", "AutoETS-lo-80": "lo", "AutoETS-hi-80": "hi"})
                      .assign(method="AutoETS"))
    sp = pdf[pdf.unique_id.isin(sparse_ids)]
    if not sp.empty:
        fc = StatsForecast(models=[CrostonOptimized()], freq="D", n_jobs=1).forecast(df=sp, h=h)
        frames.append(fc.rename(columns={"CrostonOptimized": "yhat"}).assign(lo=None, hi=None, method="Croston"))
    out = pd.concat(frames, ignore_index=True)
    for c in ("yhat", "lo", "hi"):
        out[c] = pd.to_numeric(out[c]).clip(lower=0)
    return out


def forecast(facts: pl.DataFrame, today: date, horizon: int = 30, display_start: date | None = None) -> dict:
    end = today - timedelta(days=1)  # today is partial
    display_start = display_start or end - timedelta(days=59)
    hist = facts.filter(pl.col("day").is_between(end - timedelta(days=HISTORY - 1), end))
    if hist.is_empty():
        return {"total": [], "platforms": {}, "skus": [], "summary": None}

    rev = pl.concat([
        hist.group_by("day").agg(pl.col("gmv").sum().alias("y")).with_columns(unique_id=pl.lit("TOTAL")),
        hist.group_by("platform", "day").agg(pl.col("gmv").sum().alias("y")).rename({"platform": "unique_id"}),
    ], how="diagonal").rename({"day": "ds"}).select("unique_id", "ds", "y")
    qty = (hist.group_by("sku", "day").agg(pl.col("qty").sum().cast(pl.Float64).alias("y"))
           .rename({"sku": "unique_id", "day": "ds"}))

    fc_rev = _run(_complete(rev, end), horizon)
    fc_qty = _run(_complete(qty, end), horizon)

    def series(uid: str) -> list[dict]:
        actual = rev.filter((pl.col("unique_id") == uid) & (pl.col("ds") >= display_start)).sort("ds")
        pts = [{"ds": r["ds"].isoformat(), "actual": round(r["y"])} for r in actual.to_dicts()]
        f = fc_rev[fc_rev.unique_id == uid]
        pts += [{"ds": r.ds.date().isoformat(), "yhat": round(r.yhat),
                 "lo": None if pd.isna(r.lo) else round(r.lo), "hi": None if pd.isna(r.hi) else round(r.hi)}
                for r in f.itertuples()]
        return pts

    names = dict(hist.group_by("sku").agg(pl.col("product_name").first()).iter_rows())
    skus = []
    for uid, g in fc_qty.groupby("unique_id"):
        h = qty.filter(pl.col("unique_id") == uid)
        last7 = h.filter(pl.col("ds") > end - timedelta(days=7))["y"].sum()
        last30 = h.filter(pl.col("ds") > end - timedelta(days=30))["y"].sum()
        n7, n30 = g.yhat.head(7).sum(), g.yhat.head(30).sum()
        skus.append({"sku": uid, "name": names.get(uid, ""), "method": g.method.iloc[0],
                     "last7": round(last7), "last30": round(last30), "next7": round(n7), "next30": round(n30),
                     "change": round(n30 / last30 - 1, 4) if last30 else None,
                     "daily_demand": round(n30 / 30, 2)})
    skus.sort(key=lambda x: -x["next30"])

    tot = fc_rev[fc_rev.unique_id == "TOTAL"]
    last7 = rev.filter((pl.col("unique_id") == "TOTAL") & (pl.col("ds") > end - timedelta(days=7)))["y"].sum()
    next7 = float(tot.yhat.head(7).sum())
    # anomaly detection on last 30 days of total revenue (rolling z-score)
    daily = (rev.filter(pl.col("unique_id") == "TOTAL").sort("ds")
             .with_columns(mu=pl.col("y").rolling_mean(28).shift(1), sd=pl.col("y").rolling_std(28).shift(1))
             .with_columns(z=(pl.col("y") - pl.col("mu")) / pl.col("sd"))
             .filter((pl.col("ds") > end - timedelta(days=30)) & (pl.col("z").abs() > 3)))
    return {
        "horizon": horizon,
        "total": series("TOTAL"),
        "platforms": {p: series(p) for p in hist["platform"].unique().to_list()},
        "skus": skus,
        "anomalies": [{"ds": r["ds"].isoformat(), "value": round(r["y"]), "z": round(r["z"], 1)} for r in daily.to_dicts()],
        "summary": {"next7": round(next7), "last7": round(last7), "next30": round(float(tot.yhat.sum())),
                    "change_next7": round(next7 / last7 - 1, 4) if last7 else None},
    }
