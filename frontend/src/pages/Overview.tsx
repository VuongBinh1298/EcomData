import { Link } from "react-router-dom";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "../api";
import DateRange, { fmtD } from "../components/DateRange";
import { Card, ChartTooltip, Hero, Insight, Kpi, Loading, PlatformLegend, Table } from "../components/ui";
import { PF_COLOR, PF_LABEL, PLATFORMS, ddmm, num, pct, short, vnd, vndK } from "../format";
import { useRangeQuery } from "../rangeQuery";

type S = "good" | "warn" | "bad" | "na";

export default function Overview() {
  const { range, setRange, q } = useRangeQuery<any>("/overview", "30");
  const chart = useRangeQuery<any>("/overview", "30");
  const ins = useApi<any[]>(`/insights?start=${range.start}&end=${range.end}`);
  const health = useApi<any>("/health-check");
  const cash = useApi<any>("/cashflow");
  const st = useApi<any>("/status");
  const th = st.data?.thresholds;
  const d = q.data;
  const cd = chart.q.data;
  const keys = PLATFORMS.filter((p) => cd?.daily?.[0] && p in cd.daily[0]);
  const today = st.data?.today;
  const daily = (cd?.daily ?? []).filter((r: any) => !today || r.day < today); // today is partial

  const marginSt: S = !d || !th ? "na" : d.kpis.net_margin >= th.min_net_margin_pct / 100 ? "good" : d.kpis.net_margin >= th.min_net_margin_pct / 200 ? "warn" : "bad";
  const roasSt: S = !d?.kpis.roas || !th ? "na" : d.kpis.roas >= th.min_roas ? "good" : d.kpis.roas >= th.min_roas * 0.75 ? "warn" : "bad";
  const h = health.data;
  const cs = cash.data;
  const pending = cs ? cs.summary.pending_settlement.total + cs.summary.in_transit.total : 0;
  const cashSt: S = !cs ? "na" : cs.overdue.amount <= 0 ? "good" : cs.overdue.amount < pending * 0.05 ? "warn" : "bad";

  return (
    <>
      <div className="toolbar"><h2 style={{ flex: 1 }}>Tổng quan bán hàng</h2><DateRange value={range} onChange={setRange} /></div>
      <Loading q={q} />
      {d && (
        <>
          <div className="hero">
            <Hero label="Lợi nhuận ròng (sau ads)" value={vndK(d.kpis.net_profit)} title={vnd(d.kpis.net_profit)} status={marginSt}
              statusText={`Biên ${pct(d.kpis.net_margin)}`} delta={d.growth.net_profit}
              sub={<>Trước ads {vndK(d.kpis.profit)} · Ads {vndK(d.kpis.ads)}{d.kpis.provisional_fee > 0 && <> · Phí sàn tạm tính {vndK(d.kpis.provisional_fee)} (đơn chưa quyết toán)</>}{d.kpis.sample_cost > 0 && <> · Hàng mẫu KOC {vndK(d.kpis.sample_cost)}</>}{th && <> · Mục tiêu biên ≥ {th.min_net_margin_pct}%</>}</>} />
            <Hero label={h ? `GMV tháng ${h.month.slice(5)} vs kế hoạch` : "GMV vs kế hoạch"} value={h ? pct(h.overall.pct_to_date) : "–"}
              status={h?.overall.status ?? "na"} statusText={h ? (h.overall.gap >= 0 ? "Vượt tiến độ" : "Chậm tiến độ") : undefined}
              sub={h ? <>Đạt {vndK(h.overall.actual)} / {vndK(h.overall.target_to_date)} luỹ kế · cần {vndK(h.overall.need_per_day)}/ngày · <Link to="/health">Chi tiết →</Link></>
                : <span>Chưa có kế hoạch tháng này</span>} />
            <Hero label="Tiền chờ về ví" value={cs ? vndK(pending) : "–"} title={cs ? vnd(pending) : ""} status={cashSt}
              statusText={cs ? (cs.overdue.amount > 0 ? `Quá hạn ${vndK(cs.overdue.amount)}` : "Không quá hạn") : undefined}
              sub={cs && <>Chờ đối soát {vndK(cs.summary.pending_settlement.total)} · Đang giao {vndK(cs.summary.in_transit.total)} · <Link to="/cashflow">Dòng tiền →</Link></>} />
            <Hero label="ROAS tổng (GMV / tất cả chi phí ads)" value={d.kpis.roas ? `${d.kpis.roas.toLocaleString("vi-VN")}x` : "–"} status={roasSt}
              statusText={d.kpis.roas ? undefined : "Chưa nhập ads"}
              sub={d.kpis.roas ? <>Ads {vndK(d.kpis.ads)}{d.kpis.roas_gmvmax != null && <> · ROAS GMV Max {d.kpis.roas_gmvmax}x</>}{th && <> · Mục tiêu ≥ {th.min_roas}x</>}</> : <Link to="/inputs">Nhập chi phí ads →</Link>} />
          </div>
          <div className="grid kpis secondary">
            <Kpi label="GMV" value={vndK(d.kpis.gmv)} title={vnd(d.kpis.gmv)} delta={d.growth.gmv} sub={d.kpis.gmv_source === "shop_performance" ? undefined : d.kpis.gmv_source === "mixed" ? "Tạm tính: một phần ngày chưa có số TikTok" : "Tạm tính theo đơn (TikTok chưa công bố)"} />
            <Kpi label="Doanh thu thuần" value={vndK(d.kpis.net_revenue)} title={vnd(d.kpis.net_revenue)} delta={d.growth.net_revenue} />
            <Kpi label="Đơn hàng" value={num(d.kpis.orders)} delta={d.growth.orders} />
            <Kpi label="AOV" value={vndK(d.kpis.aov)} title={vnd(d.kpis.aov)} delta={d.growth.aov} />
            <Kpi label="Tỷ lệ huỷ / hoàn" value={`${pct(d.kpis.cancel_rate)} / ${pct(d.kpis.return_rate)}`} />
            <Kpi label="ROAS GMV Max" value={d.kpis.roas_gmvmax != null ? `${d.kpis.roas_gmvmax}x` : "–"} sub={d.kpis.gmvmax_ads ? `Chi phí GMV Max ${vndK(d.kpis.gmvmax_ads)}` : "Chưa có chi phí GMV Max"} />
          </div>
          <p className="sub" style={{ marginTop: -6, marginBottom: 16 }}>
            So sánh với kỳ trước cùng độ dài: {fmtD(d.period.prev_start)} → {fmtD(d.period.prev_end)}
          </p>
        </>
      )}
      <Card title="GMV theo ngày, theo sàn" sub="Hôm nay chưa trọn ngày nên không vẽ" right={<DateRange compact value={chart.range} onChange={chart.setRange} />}>
        <Loading q={chart.q} />
        <PlatformLegend keys={keys} />
        <ResponsiveContainer width="100%" height={300}>
          <LineChart data={daily} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
            <CartesianGrid vertical={false} />
            <XAxis dataKey="day" tickFormatter={ddmm} minTickGap={24} tickLine={false} />
            <YAxis tickFormatter={short} width={56} axisLine={false} tickLine={false} />
            <Tooltip content={<ChartTooltip fmt={vnd} labelFmt={ddmm} />} cursor={{ stroke: "var(--axis)" }} />
            {keys.map((k) => (
              <Line isAnimationActive={false} key={k} dataKey={k} stroke={PF_COLOR[k]} strokeWidth={2} dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--surface)" }} />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </Card>
      {d && (
        <Card title="Chi tiêu ads và GMV theo ngày" sub="Nét liền: GMV · Nét đứt: tổng chi tiêu ads. Dữ liệu từ bảng ROAS theo ngày bên dưới (cùng khoảng ngày), hôm nay chưa trọn nên không vẽ">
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
        <div className="grid cols-2">
          <Card title="Hiệu suất theo sàn" sub={`${fmtD(d.period.start)} → ${fmtD(d.period.end)}`}>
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
          <Card title="Gợi ý & cảnh báo" sub="Tự động phân tích sau mỗi lần sync">
            <Loading q={ins} />
            <div className="scroll" style={{ maxHeight: 360 }}>
              {ins.data?.length === 0 && <p className="muted">Không có cảnh báo.</p>}
              {ins.data?.map((i, n) => <Insight key={n} {...i} />)}
            </div>
          </Card>
        </div>
      )}
    </>
  );
}
