import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import DateRange from "../components/DateRange";
import { useRangeQuery } from "../rangeQuery";
import { Card, ChartTooltip, Kpi, Loading, PlatformLegend, PlatformTabs, Table, useLivePlatforms } from "../components/ui";
import { PF_COLOR, PF_LABEL, PLATFORMS, ddmm, num, short, vnd, vndK } from "../format";

function Stacked({ data }: { data: any[] }) {
  const keys = PLATFORMS.filter((p) => data.some((r) => p in r));
  return (
    <>
      <PlatformLegend keys={keys} />
      <ResponsiveContainer width="100%" height={260}>
        <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barCategoryGap="20%">
          <CartesianGrid vertical={false} />
          <XAxis dataKey="day" tickFormatter={ddmm} minTickGap={16} tickLine={false} />
          <YAxis tickFormatter={short} width={56} axisLine={false} tickLine={false} />
          <Tooltip content={<ChartTooltip fmt={vnd} labelFmt={ddmm} />} cursor={{ fill: "var(--grid)", opacity: 0.4 }} />
          {keys.map((k, i) => (
            <Bar isAnimationActive={false} key={k} dataKey={k} stackId="a" fill={PF_COLOR[k]} stroke="var(--surface)" strokeWidth={1}
              radius={i === keys.length - 1 ? [4, 4, 0, 0] : 0} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </>
  );
}

const pfCell = (v: string) => PF_LABEL[v] ?? v;

export default function Cashflow() {
  const live = useLivePlatforms();
  const [pf, setPf] = useState("all");
  const extra = `&platform=${pf}`;
  const { range, setRange, q } = useRangeQuery<any>("/cashflow", "90", extra);
  const proj = useRangeQuery<any>("/cashflow", "90", extra);
  const act = useRangeQuery<any>("/cashflow", "30", extra);
  const d = q.data;
  return (
    <>
      <div className="toolbar"><h2 style={{ flex: 1 }}>Dòng tiền</h2><span className="muted">Đơn tạo trong khoảng</span><DateRange value={range} onChange={setRange} /></div>
      <PlatformTabs value={pf} onChange={setPf} platforms={live} />
      <Loading q={q} />
      {d && (
        <>
          <div className="grid kpis">
            <Kpi label={`Đã về ví (${num(d.summary.settled.orders)} đơn)`} value={vndK(d.summary.settled.total)} title={vnd(d.summary.settled.total)} />
            <Kpi label={`Chờ đối soát (${num(d.summary.pending_settlement.orders)} đơn)`} value={vndK(d.summary.pending_settlement.total)} title={vnd(d.summary.pending_settlement.total)} />
            <Kpi label={`Đang giao / chờ giao (${num(d.summary.in_transit.orders)} đơn)`} value={vndK(d.summary.in_transit.total)} title={vnd(d.summary.in_transit.total)} />
            <Kpi label={`Quá hạn chưa về (${num(d.overdue.orders)} đơn)`} value={vndK(d.overdue.amount)} title={vnd(d.overdue.amount)} />
            <Kpi label={`Phí hoàn hàng (${num(d.summary.returned_loss.orders)} đơn)`} value={vndK(d.summary.returned_loss.total)} title={vnd(d.summary.returned_loss.total)} />
            <Kpi label={`GMV bị huỷ (${num(d.summary.cancelled_gmv.orders)} đơn)`} value={vndK(d.summary.cancelled_gmv.total)} title={vnd(d.summary.cancelled_gmv.total)} />
          </div>
          <div className="grid cols-2">
            <Card title="Dự kiến tiền về theo ngày" sub="Đơn tạo trong khoảng đã chọn · ngày giao + thời gian đối soát TB"
              right={<DateRange compact value={proj.range} onChange={proj.setRange} />}>
              <Loading q={proj.q} />{proj.q.data && <Stacked data={proj.q.data.projected_daily} />}
            </Card>
            <Card title="Tiền thực tế đã về ví" sub="Theo ngày tiền về" right={<DateRange compact value={act.range} onChange={act.setRange} />}>
              <Loading q={act.q} />{act.q.data && <Stacked data={act.q.data.actual_daily} />}
            </Card>
          </div>
          <Card title="Thời gian đối soát trung bình">
            <Table rows={d.settle_lag} cols={[
              { key: "platform", label: "Sàn", left: true, fmt: pfCell },
              { key: "avg_delivery_days", label: "Đặt → giao (ngày)" },
              { key: "avg_settle_days", label: "Giao → tiền về (ngày)" },
            ]} />
          </Card>
          <div className="grid cols-2">
            <Card title="Đơn quá hạn chưa về ví" sub="Quá ngày dự kiến quá số ngày cho phép (cấu hình admin) — cần liên hệ sàn">
              <Table rows={d.overdue.items} cols={[
                { key: "platform", label: "Sàn", left: true, fmt: pfCell },
                { key: "order_id", label: "Mã đơn", left: true },
                { key: "status", label: "Trạng thái", left: true },
                { key: "escrow_amount", label: "Dự kiến", fmt: vnd },
                { key: "expected", label: "Hạn", fmt: (v) => new Date(v).toLocaleDateString("vi-VN") },
              ]} />
            </Card>
            <Card title="Đối soát lệch tiền" sub={`${num(d.mismatches.orders)} đơn · chênh ${vnd(d.mismatches.amount)}`}>
              <Table rows={d.mismatches.items} cols={[
                { key: "platform", label: "Sàn", left: true, fmt: pfCell },
                { key: "order_id", label: "Mã đơn", left: true },
                { key: "escrow_amount", label: "Dự kiến", fmt: vnd },
                { key: "amount", label: "Thực nhận", fmt: vnd },
                { key: "diff", label: "Chênh", fmt: (v) => <span className={v < 0 ? "neg" : ""}>{vnd(v)}</span> },
              ]} />
            </Card>
          </div>
        </>
      )}
    </>
  );
}
