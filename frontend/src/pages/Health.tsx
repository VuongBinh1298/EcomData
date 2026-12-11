import { useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "../api";
import { St, StatusBadge } from "../components/Status";
import { Card, Loading, Table } from "../components/ui";
import { PF_COLOR, ddmm, num, pct, short, vnd, vndK } from "../format";

const BAR: Record<string, string> = { good: "var(--good)", warn: "var(--warning)", bad: "var(--critical)", na: "var(--axis)" };
const fmtVal = (v: number | null, f: string) => v == null ? "–" : f === "vnd" ? vnd(v) : f === "pct" ? pct(v) : f === "x" ? `${v.toLocaleString("vi-VN")}x` : num(v);

function Progress({ v, s }: { v: number | null; s: St }) {
  return (
    <div style={{ minWidth: 120 }}>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}><StatusBadge s={s} text={pct(v)} /></div>
      <div className="bar" role="img" aria-label={`Đạt ${pct(v)}`}><i style={{ width: `${Math.min(100, (v ?? 0) * 100)}%`, background: BAR[s] }} /></div>
    </div>
  );
}

function PaceTip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="tooltip"><b>{ddmm(label)}</b>
      <div className="row"><span>Kế hoạch luỹ kế</span><span>{vnd(p.cum_target)}</span></div>
      {p.cum_actual != null && <div className="row"><span>Thực tế luỹ kế</span><span>{vnd(p.cum_actual)}</span></div>}
      {p.cum_actual != null && <div className="row"><span>% đạt</span><span>{pct(p.cum_actual / p.cum_target)}</span></div>}
      <div className="row"><span>Kế hoạch ngày</span><span>{vnd(p.target)}</span></div>
      {p.actual != null && <div className="row"><span>Thực tế ngày</span><span>{vnd(p.actual)}</span></div>}
    </div>
  );
}

export default function Health() {
  const months = useApi<string[]>("/health-check/months", { refetch: false });
  const [month, setMonth] = useState<string>("");
  const m = month || months.data?.[0] || "";
  const q = useApi<any>(m ? `/health-check?month=${m}` : null);
  const st = useApi<any>("/status");
  const d = q.data;
  const live = st.data && Object.values(st.data.sources).some((s) => s === "live");

  return (
    <>
      <div className="toolbar">
        <h2 style={{ flex: 1 }}>Health — so với kế hoạch</h2>
        <label className="muted" htmlFor="m">Tháng</label>
        <select id="m" value={m} onChange={(e) => setMonth(e.target.value)}>
          {months.data?.map((x) => <option key={x} value={x}>{x.slice(5)}/{x.slice(0, 4)}</option>)}
        </select>
      </div>
      {months.data?.length === 0 && <p className="muted">Chưa có kế hoạch. Admin upload ở trang Cấu hình.</p>}
      <Loading q={q} />
      {d && (
        <>
          <div className="notice">
            Base: <b>{d.plan_name}</b>. Tính trên các ngày đã trọn (đến {d.asof ? ddmm(d.asof) : "–"}), giống Dashboard trong sheet.
            {st.data && <> Nguồn đơn hiện tại: {Object.entries(st.data.sources).map(([k, v]) => `${k}=${v}`).join(", ")}
              {!live || Object.values(st.data.sources).some((s) => s === "mock") ? " — có nguồn mock/sandbox nên đây là số minh hoạ, chưa phải số thật của shop." : ""}</>}
          </div>
          <div className="card banner">
            <div>
              <div className="label muted">Điểm sức khoẻ</div>
              <div className="score">{d.score ?? "–"}<span className="muted" style={{ fontSize: 16 }}>/100</span></div>
            </div>
            <div style={{ flex: 1, minWidth: 260 }}>
              <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
                <b style={{ fontSize: 18 }}>Tiến độ GMV: {pct(d.overall.pct_to_date)} kế hoạch luỹ kế</b>
                <StatusBadge s={d.overall.status} text={d.overall.gap >= 0 ? `Vượt ${vndK(d.overall.gap)}` : `Thiếu ${vndK(-d.overall.gap)}`} />
              </div>
              <div className="bar" style={{ height: 12 }}><i style={{ width: `${Math.min(100, d.overall.pct_month * 100)}%`, background: BAR[d.overall.status] }} /></div>
              <div className="sub" style={{ marginTop: 6 }}>
                Đã bán {vnd(d.overall.actual)} / {vnd(d.overall.target_month)} tháng ({pct(d.overall.pct_month)}) · ngày {d.days_elapsed}/{d.days_in_month} ·
                còn {d.days_remaining} ngày, cần <b>{vnd(d.overall.need_per_day)}/ngày</b> · run-rate dự kiến cuối tháng {vndK(d.overall.projected)} ({pct(d.overall.projected_pct)})
              </div>
            </div>
          </div>

          <Card title="Luỹ kế thực tế vs kế hoạch" sub={`Ngưỡng: tốt ≥ ${pct(d.thresholds.good, 0)}, cảnh báo ≥ ${pct(d.thresholds.warn, 0)} kế hoạch luỹ kế`}>
            <div className="legend">
              <span><i style={{ background: "var(--axis)" }} />Kế hoạch luỹ kế</span>
              <span><i style={{ background: "var(--s1)" }} />Thực tế luỹ kế</span>
            </div>
            <ResponsiveContainer width="100%" height={280}>
              <LineChart data={d.series} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid vertical={false} />
                <XAxis dataKey="day" tickFormatter={ddmm} minTickGap={20} tickLine={false} />
                <YAxis tickFormatter={short} width={56} axisLine={false} tickLine={false} />
                <Tooltip content={<PaceTip />} cursor={{ stroke: "var(--axis)" }} />
                {d.weeks.slice(1).map((w: any) => <ReferenceLine key={w.start} x={w.start} stroke="var(--grid)" strokeDasharray="3 3" />)}
                <Line isAnimationActive={false} dataKey="cum_target" stroke="var(--axis)" strokeWidth={2} strokeDasharray="6 4" dot={false} />
                <Line isAnimationActive={false} dataKey="cum_actual" stroke="var(--s1)" strokeWidth={2} dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--surface)" }} />
              </LineChart>
            </ResponsiveContainer>
          </Card>

          <Card title="Chỉ số vận hành so với base">
            <div className="metric-grid">
              {d.metrics.map((x: any) => (
                <div className="metric" key={x.key}>
                  <div className="top"><span className="muted">{x.label}</span><StatusBadge s={x.status} /></div>
                  <div className="v">{fmtVal(x.actual, x.fmt)}</div>
                  <div className="sub">Base {x.key === "cancel_rate" || x.key === "return_rate" ? "≤" : "≥"} {fmtVal(x.base, x.fmt)} · {x.hint}</div>
                </div>
              ))}
            </div>
          </Card>

          <div className="grid cols-2">
            <Card title="Theo kênh" sub="Kế hoạch luỹ kế chia theo tỷ trọng kênh trong kế hoạch tháng">
              <Table<any> rows={d.channels} cols={[
                { key: "label", label: "Kênh", left: true, fmt: (v, r) => <><i style={{ display: "inline-block", width: 8, height: 8, borderRadius: 2, background: PF_COLOR[r.platform], marginRight: 6 }} />{v}</> },
                { key: "target_to_date", label: "KH luỹ kế", fmt: vndK },
                { key: "actual", label: "Thực tế", fmt: vndK },
                { key: "pct_to_date", label: "% đạt", fmt: (v, r) => <Progress v={v} s={r.status} /> },
                { key: "need_per_day", label: "Cần/ngày", fmt: vndK },
                { key: "projected_pct", label: "Dự kiến tháng", fmt: (v) => pct(v) },
              ]} />
            </Card>
            <Card title="Theo tuần">
              <Table<any> rows={d.weeks} cols={[
                { key: "label", label: "Tuần", left: true },
                { key: "target", label: "Kế hoạch", fmt: vndK },
                { key: "actual", label: "Thực tế", fmt: vndK },
                { key: "pct_to_date", label: "% đạt (đến nay)", fmt: (v, r) => r.state === "future" ? <span className="muted">chưa tới</span> : <Progress v={v} s={r.status} /> },
              ]} />
            </Card>
          </div>

          <Card title="Nguồn doanh thu theo kế hoạch" sub="API đơn hàng của sàn không trả về nguồn (LIVE / video / affiliate / ads), nên phần này chỉ hiển thị kế hoạch để đối chiếu thủ công">
            <div className="metric-grid">
              {d.channels.map((c: any) => (
                <div className="metric" key={c.platform}>
                  <b>{c.label}</b> · {vndK(c.target_month)}
                  {Object.entries(c.sources).map(([k, v]: any) => (
                    <div className="row" key={k} style={{ display: "flex", justifyContent: "space-between", fontSize: 13, marginTop: 4 }}>
                      <span className="muted">{k}</span><span>{vndK(v)} · {pct(v / c.target_month, 0)}</span>
                    </div>))}
                </div>))}
            </div>
          </Card>

          <Card title="SKU so với kế hoạch" sub={`${d.sku_matched}/${d.skus.length} SKU kế hoạch khớp được với dữ liệu đơn (theo mã SKU hoặc tên sản phẩm). SKU không khớp → điền "sku" trong file kế hoạch.`}>
            <Table<any> rows={d.skus} initialSort="target_month" cols={[
              { key: "name", label: "Sản phẩm", left: true },
              { key: "group", label: "Nhóm", left: true },
              { key: "target_month", label: "KH tháng", fmt: vndK },
              { key: "target_to_date", label: "KH luỹ kế", fmt: vndK },
              { key: "actual", label: "Thực tế", fmt: (v, r) => r.matched ? vndK(v) : <span className="muted">chưa khớp</span> },
              { key: "pct_to_date", label: "% đạt", fmt: (v, r) => r.matched ? <Progress v={v} s={r.status} /> : <StatusBadge s="na" /> },
            ]} />
          </Card>
        </>
      )}
    </>
  );
}
