import { Link } from "react-router-dom";
import { useState } from "react";
import { Area, AreaChart, Cell, CartesianGrid, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "../api";
import DateRange, { fmtD } from "../components/DateRange";
import { Card, ChartTooltip, Delta, Hero, Insight, Loading, PlatformLegend, Table } from "../components/ui";
import { PF_COLOR, PF_LABEL, PLATFORMS, ddmm, num, pct, short, vnd, vndK } from "../format";
import { useRangeQuery } from "../rangeQuery";

type S = "good" | "warn" | "bad" | "na";
type Col = { key: string; label: string; left?: boolean; fmt?: (v: any) => any };

// Chỉ hiện cột có ít nhất một dòng có dữ liệu (cột không tính được thì bỏ).
const usable = (rows: any[], cols: Col[]) => cols.filter((c) => rows.some((r) => r[c.key] != null));
const dash = (v: number | null | undefined, f: (x: number) => string) => (v == null ? "–" : f(v));

// Sparkline: no axes, no animation, one series.
function Spark({ data, dataKey, color = "var(--s1)" }: { data: any[]; dataKey: string; color?: string }) {
  if (!data.length) return null;
  return (
    <ResponsiveContainer width="100%" height={70}>
      <AreaChart data={data} margin={{ top: 4, right: 0, left: 0, bottom: 0 }}>
        <Area isAnimationActive={false} type="monotone" dataKey={dataKey} stroke={color} fill={color} fillOpacity={0.18} strokeWidth={2} dot={false} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

// Footer tile inside a panel.
function Mini({ label, value, delta, invert }: { label: string; value: string; delta?: number | null; invert?: boolean }) {
  return (
    <div>
      <div className="muted" style={{ fontSize: 12 }}>{label}</div>
      <div style={{ fontSize: 17, fontWeight: 600, margin: "2px 0" }}>{value}</div>
      {delta !== undefined && <Delta v={delta} invert={invert} />}
    </div>
  );
}

// Donut with a centre-free ring; colours are passed in, legend is rendered by the caller.
function Donut({ items }: { items: { name: string; value: number; color: string }[] }) {
  const total = items.reduce((s, x) => s + x.value, 0);
  if (!total) return null;
  return (
    <ResponsiveContainer width="100%" height={170}>
      <PieChart>
        <Pie data={items} dataKey="value" nameKey="name" innerRadius={48} outerRadius={70} isAnimationActive={false} stroke="none">
          {items.map((x) => <Cell key={x.name} fill={x.color} />)}
        </Pie>
        <Tooltip content={<ChartTooltip fmt={vnd} />} />
      </PieChart>
    </ResponsiveContainer>
  );
}

function Legend({ items }: { items: { name: string; color: string }[] }) {
  return (
    <div className="legend" style={{ justifyContent: "center" }}>
      {items.map((x) => <span key={x.name}><i style={{ background: x.color }} />{x.name}</span>)}
    </div>
  );
}

const TABS = ["all", ...PLATFORMS] as const;

export default function Overview() {
  const [pf, setPf] = useState<string>("all");
  const st = useApi<any>("/status");
  const { range, setRange, q } = useRangeQuery<any>("/overview", "30", `&platform=${pf}`);
  const chart = useRangeQuery<any>("/overview", "30");
  const ins = useApi<any[]>(`/insights?start=${range.start}&end=${range.end}&platform=${pf}`);
  const health = useApi<any>("/health-check");
  const cash = useApi<any>(`/cashflow?platform=${pf}`);
  const sources: Record<string, string> = st.data?.sources ?? {};
  const th = st.data?.thresholds;
  const d = q.data;
  const cd = chart.q.data;
  const keys = PLATFORMS.filter((p) => cd?.daily?.[0] && p in cd.daily[0]);
  const today = st.data?.today;
  const daily = (cd?.daily ?? []).filter((r: any) => !today || r.day < today); // today is partial
  const k = d?.kpis;
  const g = d?.growth;
  const fn = d?.funnel;
  const cust = d?.customers;

  // Headline series use the query range; today is partial and dropped.
  const gmvSpark = (d?.daily ?? []).filter((r: any) => !today || r.day < today)
    .map((r: any) => ({ day: r.day, gmv: PLATFORMS.reduce((s, p) => s + (Number(r[p]) || 0), 0) }));
  const roasSpark = (d?.roas_daily ?? []).filter((r: any) => (!today || r.day < today) && r.roas != null);

  const marginSt: S = !d || !th ? "na" : d.kpis.net_margin >= th.min_net_margin_pct / 100 ? "good" : d.kpis.net_margin >= th.min_net_margin_pct / 200 ? "warn" : "bad";
  const roasSt: S = !k?.roas || !th ? "na" : k.roas >= th.min_roas ? "good" : k.roas >= th.min_roas * 0.75 ? "warn" : "bad";
  const h = health.data;
  const cs = cash.data;
  const pending = cs ? cs.summary.pending_settlement.total + cs.summary.in_transit.total : 0;
  const cashSt: S = !cs ? "na" : cs.overdue.amount <= 0 ? "good" : cs.overdue.amount < pending * 0.05 ? "warn" : "bad";

  const typeColors = ["var(--s1)", "var(--s2)"];
  const custItems = (d?.customer_types ?? []).map((t: any, i: number) => ({ name: t.type, value: t.customers, color: typeColors[i] }));
  const adsRows: any[] = d?.ads_channels ?? [];
  const adsTotal = adsRows.reduce((s, r) => s + (r.spend ?? 0), 0);
  const adsItems = adsRows.map((r) => ({ name: PF_LABEL[r.platform] ?? r.platform, value: r.spend, color: PF_COLOR[r.platform] ?? "var(--ink-2)" }));
  const adsCols: Col[] = [
    { key: "platform", label: "Sàn", left: true, fmt: (v) => <><i style={{ display: "inline-block", width: 8, height: 8, borderRadius: 2, background: PF_COLOR[v], marginRight: 6 }} />{PF_LABEL[v] ?? v}</> },
    { key: "spend", label: "Chi tiêu", fmt: vnd },
    { key: "spend_growth", label: "% Δ", fmt: (v) => (v == null ? "–" : <span className={v < 0 ? "neg" : ""}>{pct(v)}</span>) },
    { key: "clicks", label: "Clicks", fmt: (v) => dash(v, num) },
    { key: "impressions", label: "Impressions", fmt: (v) => dash(v, num) },
    { key: "ctr", label: "CTR", fmt: (v) => dash(v, pct) },
    { key: "cpc", label: "CPC", fmt: (v) => dash(v, vnd) },
    { key: "cpm", label: "CPM", fmt: (v) => dash(v, vnd) },
  ];
  const dailyAdsPlats = PLATFORMS.filter((p) => (d?.ads_daily ?? []).some((r: any) => r[p] != null));
  const dailyAdsCols: Col[] = [
    { key: "day", label: "Ngày", left: true, fmt: (v) => ddmm(v) },
    { key: "total", label: "Tổng ads", fmt: vnd },
    ...dailyAdsPlats.map((p) => ({ key: p, label: PF_LABEL[p] ?? p, fmt: (v: any) => dash(v, vnd) })),
  ];
  // Bước nào không có số (ví dụ buyers) thì ẩn, không hiện 0
  const funnelSteps = fn ? [
    { label: "Impressions", value: fn.impressions },
    { label: "Lượt xem trang", value: fn.page_views },
    { label: "Visitors", value: fn.visitors },
    { label: "Buyers", value: fn.buyers },
  ].filter((x) => x.value != null) : [];
  const funnelMax = Math.max(1, ...funnelSteps.map((s) => s.value ?? 0));
  const sourceCols: Col[] = [
    { key: "source", label: "Nguồn traffic", left: true },
    { key: "impressions", label: "Impressions", fmt: (v) => dash(v, num) },
    { key: "visitors", label: "Visitors", fmt: (v) => dash(v, num) },
    { key: "buyers", label: "Buyers", fmt: (v) => dash(v, num) },
    { key: "cvr", label: "CVR", fmt: (v) => dash(v, pct) },
    { key: "gmv", label: "GMV", fmt: (v) => dash(v, vnd) },
  ];

  return (
    <div className="dash">
      <div className="toolbar"><h2 style={{ flex: 1 }}>Tổng quan bán hàng</h2><DateRange value={range} onChange={setRange} /></div>
      <div className="chips" role="tablist" aria-label="Sàn" style={{ margin: "0 0 12px" }}>
        {TABS.map((p) => {
          const off = p !== "all" && sources[p] !== "live";
          return (
            <button key={p} type="button" role="tab" aria-selected={p === pf} disabled={off}
              title={off ? "Sàn chưa kết nối API thật — chưa có số liệu" : undefined}
              className={p === pf ? "chip on" : "chip"} onClick={() => setPf(p)}>
              {p === "all" ? "Tổng" : PF_LABEL[p] ?? p}{off && " (chưa kết nối)"}
            </button>
          );
        })}
      </div>
      <Loading q={q} />
      {pf !== "all" && d && d.platforms.length === 0 && (
        <p className="muted">Sàn {PF_LABEL[pf] ?? pf} chưa có đơn hoặc chưa kết nối API trong kỳ này.</p>
      )}

      {/* Trạng thái kế hoạch và dòng tiền */}
      <div className="dash-grid">
        {pf === "all" && <Hero label={h ? `GMV tháng ${h.month.slice(5)} vs kế hoạch` : "GMV vs kế hoạch"} value={h ? pct(h.overall.pct_to_date) : "–"}
          status={h?.overall.status ?? "na"} statusText={h ? (h.overall.gap >= 0 ? "Vượt tiến độ" : "Chậm tiến độ") : undefined}
          sub={h ? <>Đạt {vndK(h.overall.actual)} / {vndK(h.overall.target_to_date)} luỹ kế · cần {vndK(h.overall.need_per_day)}/ngày · <Link to="/health">Chi tiết →</Link></>
            : <span>Chưa có kế hoạch tháng này</span>} />}
        <Hero label="Tiền chờ về ví" value={cs ? vndK(pending) : "–"} title={cs ? vnd(pending) : ""} status={cashSt}
          statusText={cs ? (cs.overdue.amount > 0 ? `Quá hạn ${vndK(cs.overdue.amount)}` : "Không quá hạn") : undefined}
          sub={cs && <>Chờ đối soát {vndK(cs.summary.pending_settlement.total)} · Đang giao {vndK(cs.summary.in_transit.total)} · <Link to="/cashflow">Dòng tiền →</Link></>} />
      </div>

      {d && k && g && (
        <>
          {/* Sales | ROI */}
          <div className="dash-grid" style={{ marginTop: 16 }}>
            <Card title="Sales" sub={k.gmv_source === "shop_performance" ? "GMV theo Shop Performance của TikTok" : k.gmv_source === "mixed" ? "Tạm tính: một phần ngày chưa có số TikTok" : "Tạm tính theo đơn (TikTok chưa công bố)"}>
              <div className="dbig" title={vnd(k.gmv)}>{vndK(k.gmv)}</div>
              <Delta v={g.gmv} />
              <Spark data={gmvSpark} dataKey="gmv" />
              <div className="dfoot">
                {fn?.cvr != null && <Mini label="Tỷ lệ chuyển đổi" value={pct(fn.cvr)} delta={fn.visitors_growth} />}
                {fn && <Mini label="Traffic (visitors)" value={num(fn.visitors)} delta={fn.visitors_growth} />}
                <Mini label="AOV" value={vndK(k.aov)} delta={g.aov} />
              </div>
            </Card>
            <Card title="ROI" sub="ROAS tổng = GMV / tất cả ads (theo ngày trong kỳ)">
              <div className="dbig">{k.roas ? `${k.roas.toLocaleString("vi-VN")}x` : "–"}</div>
              {!k.roas && <p className="sub"><Link to="/inputs">Nhập chi phí ads →</Link></p>}
              {k.roas && th && <p className="sub">Mục tiêu ROAS ≥ {th.min_roas}x · {roasSt === "good" ? "đạt" : roasSt === "warn" ? "gần ngưỡng" : roasSt === "bad" ? "dưới ngưỡng" : "chưa đủ dữ liệu"}</p>}
              <Spark data={roasSpark} dataKey="roas" color="var(--s3)" />
              <div className="dfoot">
                <Mini label="Lợi nhuận ròng" value={vndK(k.net_profit)} delta={g.net_profit} />
                <Mini label="Blended CAC" value={dash(d.cac, vndK)} />
                <Mini label="Blended ACOS" value={dash(d.acos, (x) => pct(x))} />
              </div>
            </Card>
          </div>

          {/* Store | Ad spend */}
          <div className="dash-grid" style={{ marginTop: 16 }}>
            <Card title="Store" sub="Khách = buyer có đơn hợp lệ (không huỷ/hoàn) trong kỳ">
              <div className="grid" style={{ gridTemplateColumns: "repeat(3, 1fr)", gap: 12 }}>
                <Mini label="Khách" value={dash(cust?.buyers, num)} delta={cust?.buyers_growth} />
                <Mini label="Đơn hàng" value={num(k.orders)} delta={g.orders} />
                <Mini label="Khách mới" value={dash(cust?.new, num)} />
              </div>
              <div className="grid" style={{ gridTemplateColumns: "1fr 1fr", gap: 12, alignItems: "center", marginTop: 12 }}>
                <div>
                  <Donut items={custItems} />
                  <Legend items={custItems} />
                </div>
                <Table rows={d.customer_types ?? []} cols={usable(d.customer_types ?? [], [
                  { key: "type", label: "Loại khách", left: true },
                  { key: "customers", label: "Khách", fmt: num },
                  { key: "orders", label: "Đơn", fmt: num },
                  { key: "share", label: "Tỷ trọng", fmt: (v) => dash(v, pct) },
                ])} />
              </div>
            </Card>
            <Card title="Ad spend" sub="Tổng ads từ các nguồn đã nhập/đồng bộ trong kỳ">
              <div className="dbig" title={vnd(k.ads)}>{vndK(k.ads)}</div>
              <Delta v={g.ads} invert />
              <div className="grid" style={{ gridTemplateColumns: "1fr 1fr", gap: 12, alignItems: "center", marginTop: 8 }}>
                <div>
                  <Donut items={adsItems} />
                  <Legend items={adsItems} />
                </div>
                <div className="muted" style={{ fontSize: 12 }}>
                  <div>ROAS GMV Max: <b style={{ color: "var(--ink)" }}>{k.roas_gmvmax != null ? `${k.roas_gmvmax}x` : "–"}</b></div>
                  <div>Chi phí GMV Max: <b style={{ color: "var(--ink)" }}>{k.gmvmax_ads ? vndK(k.gmvmax_ads) : "–"}</b></div>
                  <div>Tổng ads: <b style={{ color: "var(--ink)" }}>{vnd(adsTotal)}</b></div>
                </div>
              </div>
              {adsRows.length > 0 && <Table rows={adsRows} initialSort="spend" cols={usable(adsRows, adsCols)} />}
            </Card>
          </div>

          {/* Traffic / funnel (TikTok shop) */}
          {fn && (
            <div className="dash-grid" style={{ marginTop: 16 }}>
              <Card title="Traffic & phễu" sub="Shop funnel TikTok: impressions → visitors → buyers. CVR = buyers / visitors">
                <div className="dbig">{num(fn.visitors)}</div>
                <Delta v={fn.visitors_growth} />
                <div style={{ marginTop: 12 }}>
                  {funnelSteps.map((s) => (
                    <div key={s.label} style={{ display: "flex", alignItems: "center", gap: 10, margin: "6px 0", fontSize: 13 }}>
                      <div style={{ width: 130 }}>{s.label}</div>
                      <div style={{ flex: 1, background: "var(--grid)", borderRadius: 4, height: 14 }}>
                        <div style={{ width: `${((s.value ?? 0) / funnelMax) * 100}%`, background: "var(--s1)", height: "100%", borderRadius: 4 }} />
                      </div>
                      <div style={{ width: 90, textAlign: "right" }}>{num(s.value)}</div>
                    </div>
                  ))}
                </div>
                {fn.cvr != null && <div className="dfoot"><Mini label="Tỷ lệ chuyển đổi (CVR)" value={pct(fn.cvr)} /></div>}
              </Card>
              {d.traffic_sources.length > 0 && (
                <Card title="Nguồn traffic" sub="Theo nguồn shop funnel TikTok">
                  <Table rows={d.traffic_sources} initialSort="visitors" cols={usable(d.traffic_sources, sourceCols)} />
                </Card>
              )}
            </div>
          )}
        </>
      )}

      {d && (
        <div style={{ marginTop: 16 }}>
          <Card title="Gợi ý & cảnh báo" sub="Chỉ cảnh báo về đơn hàng và tiền về (quá hạn, lệch so với dự kiến, hoàn tăng)">
            <Loading q={ins} />
            <div className="scroll" style={{ maxHeight: 360 }}>
              {ins.data?.length === 0 && <p className="muted">Không có cảnh báo.</p>}
              {ins.data?.map((i, n) => <Insight key={n} {...i} />)}
            </div>
          </Card>
        </div>
      )}

      {/* Charts over time */}
      <div className="dash-grid" style={{ marginTop: 16 }}>
        <Card title="GMV theo ngày, theo sàn" sub="Hôm nay chưa trọn ngày nên không vẽ" right={<DateRange compact value={chart.range} onChange={chart.setRange} />}>
          <Loading q={chart.q} />
          <PlatformLegend keys={keys} />
          <ResponsiveContainer width="100%" height={280}>
            <LineChart data={daily} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
              <CartesianGrid vertical={false} />
              <XAxis dataKey="day" tickFormatter={ddmm} minTickGap={24} tickLine={false} />
              <YAxis tickFormatter={short} width={56} axisLine={false} tickLine={false} />
              <Tooltip content={<ChartTooltip fmt={vnd} labelFmt={ddmm} />} cursor={{ stroke: "var(--axis)" }} />
              {keys.map((key) => (
                <Line isAnimationActive={false} key={key} dataKey={key} stroke={PF_COLOR[key]} strokeWidth={2} dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--surface)" }} />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </Card>
        {d && (
          <Card title="Chi tiêu ads và GMV theo ngày" sub="Nét liền: GMV · Nét đứt: tổng chi tiêu ads. Hôm nay chưa trọn nên không vẽ">
            <ResponsiveContainer width="100%" height={280}>
              <LineChart data={d.roas_daily.filter((r: any) => !today || r.day < today)} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid vertical={false} />
                <XAxis dataKey="day" tickFormatter={ddmm} minTickGap={24} tickLine={false} />
                <YAxis tickFormatter={short} width={56} axisLine={false} tickLine={false} />
                <Tooltip content={<ChartTooltip fmt={vnd} labelFmt={ddmm} />} cursor={{ stroke: "var(--axis)" }} />
                <Line isAnimationActive={false} name="GMV" dataKey="gmv" stroke="var(--ink)" strokeWidth={2} dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--surface)" }} />
                <Line isAnimationActive={false} name="Chi tiêu ads" dataKey="ads" stroke="var(--ink-2)" strokeWidth={2} strokeDasharray="6 4" dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--surface)" }} />
              </LineChart>
            </ResponsiveContainer>
          </Card>
        )}
      </div>

      {/* Summary tables */}
      {d && (d.ads_daily ?? []).length > 0 && (
        <Card title="Summary: chi tiêu ads theo ngày" sub={d.ads_last_day ? `Tổng và theo sàn. Dữ liệu ads mới nhất: ${fmtD(d.ads_last_day)} (ads đang import từ file, ngày sau đó chưa có số)` : "Tổng và theo sàn"}>
          <Table rows={d.ads_daily} initialSort="day" cols={usable(d.ads_daily, dailyAdsCols)} />
        </Card>
      )}
      {d && (
        <Card title="ROAS theo ngày" sub="ROAS tổng = GMV / tất cả ads · ROAS GMV Max = doanh thu GMV Max / chi phí GMV Max">
          <Table rows={d.roas_daily} initialSort="day" cols={[
            { key: "day", label: "Ngày", left: true, fmt: (v) => ddmm(v) },
            { key: "gmv", label: "GMV", fmt: vnd },
            { key: "ads", label: "Tổng ads", fmt: vnd },
            { key: "roas", label: "ROAS tổng", fmt: (v) => (v == null ? "–" : `${v}x`) },
            { key: "gmvmax_ads", label: "Ads GMV Max", fmt: vnd },
            { key: "roas_gmvmax", label: "ROAS GMV Max", fmt: (v) => (v == null ? "–" : `${v}x`) },
          ]} />
        </Card>
      )}

      {d && (
        <div className="dash-grid">
          <Card title="Hiệu suất theo sàn" sub={`${fmtD(d.period.start)} → ${fmtD(d.period.end)} · chỉ hiện sàn đã kết nối API và có đơn trong kỳ`}>
            <Table rows={d.platforms} initialSort="gmv" cols={[
              { key: "platform", label: "Sàn", left: true, fmt: (v) => <><i style={{ display: "inline-block", width: 8, height: 8, borderRadius: 2, background: PF_COLOR[v], marginRight: 6 }} />{PF_LABEL[v]}</> },
              { key: "gmv", label: "GMV", fmt: vnd },
              { key: "gmv_growth", label: "Tăng trưởng", fmt: (v) => <span className={v < 0 ? "neg" : ""}>{pct(v)}</span> },
              { key: "orders", label: "Đơn", fmt: num },
              { key: "profit", label: "Lợi nhuận", fmt: (v) => <span className={v < 0 ? "neg" : ""}>{vnd(v)}</span> },
              { key: "margin", label: "Biên", fmt: (v) => pct(v) },
              { key: "return_rate", label: "Hoàn", fmt: (v) => pct(v) },
            ]} />
          </Card>
        </div>
      )}
    </div>
  );
}
