import { useState } from "react";
import { Area, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "../api";
import DateRange, { lastN } from "../components/DateRange";
import { Card, Kpi, Loading, Table } from "../components/ui";
import { PF_LABEL, ddmm, num, pct, short, vnd, vndK } from "../format";

function FcTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="tooltip"><b>{ddmm(label)}</b>
      {p.actual != null && <div className="row"><span>Thực tế</span><span>{vnd(p.actual)}</span></div>}
      {p.yhat != null && <div className="row"><span>Dự báo</span><span>{vnd(p.yhat)}</span></div>}
      {p.lo != null && <div className="row"><span>Khoảng 80%</span><span>{short(p.lo)} – {short(p.hi)}</span></div>}
    </div>
  );
}

export default function Forecast() {
  const [horizon, setHorizon] = useState(30);
  const [series, setSeries] = useState("TOTAL");
  const [view, setView] = useState(lastN(60));
  const q = useApi<any>(`/forecast?horizon=${horizon}&start=${view.start}`);
  const d = q.data;
  const all = d ? (series === "TOTAL" ? d.total : d.platforms[series]) : [];
  const data = all.filter((r: any) => r.ds >= view.start && (r.actual == null || r.ds <= view.end));
  return (
    <>
      <div className="toolbar">
        <h2>Dự báo doanh số</h2>
        <select value={series} onChange={(e) => setSeries(e.target.value)}>
          <option value="TOTAL">Tất cả sàn</option>
          {d && Object.keys(d.platforms).map((p) => <option key={p} value={p}>{PF_LABEL[p]}</option>)}
        </select>
        <select value={horizon} onChange={(e) => setHorizon(Number(e.target.value))}>
          {[14, 30, 60].map((h) => <option key={h} value={h}>{h} ngày tới</option>)}
        </select>
      </div>
      <Loading q={q} />
      {d?.summary && (
        <>
          <div className="grid kpis">
            <Kpi label="7 ngày qua" value={vndK(d.summary.last7)} title={vnd(d.summary.last7)} />
            <Kpi label="Dự báo 7 ngày tới" value={vndK(d.summary.next7)} title={vnd(d.summary.next7)} delta={d.summary.change_next7} />
            <Kpi label="Dự báo 30 ngày tới" value={vndK(d.summary.next30)} title={vnd(d.summary.next30)} />
          </div>
          <Card title="GMV thực tế & dự báo" sub="AutoETS (mùa vụ theo tuần), dải mờ = khoảng tin cậy 80%. Khoảng ngày áp cho phần thực tế; dự báo luôn kéo dài theo số ngày tới."
            right={<DateRange compact value={view} onChange={setView} />}>
            <div className="legend">
              <span><i style={{ background: "var(--s1)" }} />Thực tế</span>
              <span><i style={{ background: "var(--s2)" }} />Dự báo</span>
            </div>
            <ResponsiveContainer width="100%" height={320}>
              <ComposedChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid vertical={false} />
                <XAxis dataKey="ds" tickFormatter={ddmm} minTickGap={24} tickLine={false} />
                <YAxis tickFormatter={short} width={56} axisLine={false} tickLine={false} />
                <Tooltip content={<FcTooltip />} cursor={{ stroke: "var(--axis)" }} />
                <Area dataKey={(p: any) => (p.lo != null ? [p.lo, p.hi] : null)} stroke="none" fill="var(--s2)" fillOpacity={0.15} isAnimationActive={false} />
                <Line isAnimationActive={false} dataKey="actual" stroke="var(--s1)" strokeWidth={2} dot={false} connectNulls={false} />
                <Line isAnimationActive={false} dataKey="yhat" stroke="var(--s2)" strokeWidth={2} strokeDasharray="5 4" dot={false} />
              </ComposedChart>
            </ResponsiveContainer>
            {d.anomalies?.length > 0 && (
              <p className="sub" style={{ marginTop: 8 }}>
                Ngày bất thường (|z| &gt; 3 so với 28 ngày trước): {d.anomalies.map((a: any) => `${ddmm(a.ds)} (z=${a.z})`).join(", ")}
              </p>
            )}
          </Card>
          <Card title="Dự báo nhu cầu theo SKU" sub="Dùng để lên kế hoạch nhập hàng: tồn kho nên ≥ nhu cầu/ngày × (lead time + ngày an toàn)">
            <Table rows={d.skus} initialSort="next30" cols={[
              { key: "sku", label: "SKU", left: true },
              { key: "name", label: "Sản phẩm", left: true },
              { key: "last7", label: "Bán 7 ngày qua", fmt: num },
              { key: "next7", label: "Dự báo 7 ngày", fmt: num },
              { key: "last30", label: "Bán 30 ngày qua", fmt: num },
              { key: "next30", label: "Dự báo 30 ngày", fmt: num },
              { key: "change", label: "Thay đổi", fmt: (v) => <span className={v < 0 ? "neg" : ""}>{pct(v)}</span> },
              { key: "daily_demand", label: "Nhu cầu/ngày" },
              { key: "method", label: "Mô hình" },
            ]} />
          </Card>
        </>
      )}
    </>
  );
}
