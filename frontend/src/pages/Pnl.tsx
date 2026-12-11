import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import DateRange from "../components/DateRange";
import { useRangeQuery } from "../rangeQuery";
import { Card, Loading, Table } from "../components/ui";
import { PF_LABEL, pct, short, vnd } from "../format";

const money = (v: number) => <span className={v < 0 ? "neg" : ""}>{vnd(v)}</span>;
const COLS: any[] = [
  { key: "gmv", label: "GMV", fmt: vnd },
  { key: "seller_disc", label: "Voucher shop", fmt: vnd },
  { key: "net_revenue", label: "DT thuần", fmt: vnd },
  { key: "cogs", label: "Giá vốn", fmt: vnd },
  { key: "gross_profit", label: "LN gộp", fmt: money },
  { key: "commission", label: "Hoa hồng", fmt: vnd },
  { key: "transaction", label: "Phí thanh toán", fmt: vnd },
  { key: "service", label: "Phí dịch vụ", fmt: vnd },
  { key: "shipping", label: "Ship shop chịu", fmt: vnd },
  { key: "return_loss", label: "Phí hoàn", fmt: vnd },
  { key: "ads", label: "Quảng cáo", fmt: vnd },
  { key: "net_profit", label: "LN ròng", fmt: money },
  { key: "margin", label: "Biên ròng", fmt: (v: number) => <span className={v < 0 ? "neg" : ""}>{pct(v)}</span> },
];

export default function Pnl() {
  const [period, setPeriod] = useState("week");
  const { range, setRange, q } = useRangeQuery<any>("/pnl", "90", "&period=week");
  const chart = useRangeQuery<any>("/pnl", "90", `&period=${period}`);
  const d = q.data;
  const cd = chart.q.data;
  return (
    <>
      <div className="toolbar">
        <h2 style={{ flex: 1 }}>Báo cáo lời / lỗ</h2>
        <DateRange value={range} onChange={setRange} />
      </div>
      <Loading q={q} />
      <Card title="Lợi nhuận ròng theo kỳ" sub="Ghi nhận theo ngày đặt đơn (accrual). Chi phí ads nhập ở trang Giá vốn & Ads."
        right={<div className="daterange compact"><select value={period} onChange={(e) => setPeriod(e.target.value)} aria-label="Gom theo">
          <option value="day">Theo ngày</option><option value="week">Theo tuần</option><option value="month">Theo tháng</option>
        </select><DateRange compact value={chart.range} onChange={chart.setRange} /></div>}>
        <Loading q={chart.q} />
        {cd && (
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={cd.rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid vertical={false} />
                <XAxis dataKey="period" tickFormatter={(s) => s.slice(5).split("-").reverse().join("/")} tickLine={false} minTickGap={12} />
                <YAxis tickFormatter={short} width={56} axisLine={false} tickLine={false} />
                <ReferenceLine y={0} />
                <Tooltip cursor={{ fill: "var(--grid)", opacity: 0.4 }} content={({ active, payload }: any) => active && payload?.length ? (
                  <div className="tooltip"><b>Kỳ {payload[0].payload.period}</b>
                    <div className="row"><span>DT thuần</span><span>{vnd(payload[0].payload.net_revenue)}</span></div>
                    <div className="row"><span>LN ròng</span><span>{vnd(payload[0].value)}</span></div>
                    <div className="row"><span>Biên</span><span>{pct(payload[0].payload.margin)}</span></div></div>) : null} />
                <Bar isAnimationActive={false} dataKey="net_profit" radius={4} maxBarSize={36}>
                  {cd.rows.map((r: any) => <Cell key={r.period} fill={r.net_profit < 0 ? "var(--critical)" : "var(--s1)"} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
        )}
      </Card>
      {d && (
        <>
          <Card title="Tổng theo sàn">
            <Table rows={d.platform_totals} cols={[{ key: "platform", label: "Sàn", left: true, fmt: (v: string) => PF_LABEL[v] }, ...COLS]} />
          </Card>
          <Card title="Chi tiết theo tuần">
            <Table rows={[...d.rows].reverse()} cols={[{ key: "period", label: "Kỳ", left: true }, ...COLS]} />
          </Card>
        </>
      )}
    </>
  );
}
