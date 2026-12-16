import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import DateRange from "../components/DateRange";
import { useRangeQuery } from "../rangeQuery";
import { Card, ChartTooltip, Col, Kpi, Loading, PlatformLegend, PlatformTabs, Table, useLivePlatforms } from "../components/ui";
import { PF_COLOR, PF_LABEL, ddmm, num, short, vnd, vndK } from "../format";

// Một sàn → màu của sàn; phân biệt vào/ra bằng độ đậm, rút tiền dùng xám trung tính.
const series = (c: string) => [
  { key: "in", name: "Tiền vào", fill: c, opacity: 1 },
  { key: "out", name: "Tiền ra (phí, QC, điều chỉnh…)", fill: c, opacity: 0.45 },
  { key: "withdrawal", name: "Rút / chuyển về ngân hàng", fill: "var(--ink-2)", opacity: 0.55 },
];
// Nguồn API & giới hạn từng sàn — hiển thị để người xem biết số nào sàn không cung cấp
const SOURCE: Record<string, { api: string; note: string; out: string }> = {
  shopee: { api: "payment/get_wallet_transaction_list", note: "Giống Seller Center → Tài chính → Số dư → Dòng tiền.",
    out: "Nạp QC/Xu, điều chỉnh phí, doanh thu âm" },
  tiktok: { api: "finance/202309/withdrawals", note: "SETTLE = tiền đối soát vào số dư (đã trừ phí), WITHDRAW = rút về ngân hàng. API không trả số dư và không có khoản trừ lẻ.",
    out: "Chuyển tiền (nếu có)" },
  lazada: { api: "finance/transaction/details + finance/payout/status", note: "Từng dòng tiền hàng và phí; mỗi kỳ thanh toán về ngân hàng là một dòng rút. API không trả số dư theo giao dịch.",
    out: "Phí Lazada, marketing, vận chuyển" },
};
const KIND: Record<string, string> = { in: "Tiền vào", out: "Tiền ra", withdrawal: "Rút tiền" };
const MAX_ROWS = 500;
const money = (v: number) => <span className={v < 0 ? "neg" : ""}>{vnd(v)}</span>;
const dt = (v: string) => new Date(v).toLocaleString("vi-VN", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });

// Tab Tổng: mỗi sàn 2 series (đậm = vào, nhạt = ra + rút), màu theo sàn
const allSeries = (pfs: string[]) => pfs.flatMap((p) => [
  { key: `in_${p}`, name: `${PF_LABEL[p]}: tiền vào`, fill: PF_COLOR[p], opacity: 1 },
  { key: `out_${p}`, name: `${PF_LABEL[p]}: tiền ra + rút`, fill: PF_COLOR[p], opacity: 0.45 },
]);
const pfCell = (v: string) => PF_LABEL[v] ?? v;

function Legend({ c }: { c: string }) {
  return (
    <div className="legend">
      {series(c).map((s) => <span key={s.key}><i style={{ background: s.fill, opacity: s.opacity }} />{s.name}</span>)}
    </div>
  );
}

export default function Wallet() {
  const live = useLivePlatforms();
  const [pf, setPf] = useState("all");
  const all = pf === "all";
  const extra = `&platform=${pf}`;
  const { range, setRange, q } = useRangeQuery<any>("/wallet", "30", extra);
  const flow = useRangeQuery<any>("/wallet", "30", extra);
  const bal = useRangeQuery<any>("/wallet", "90", extra);
  const [filter, setFilter] = useState("all");
  const C = PF_COLOR[pf], src = SOURCE[pf];
  const pfs: string[] = q.data?.platforms ?? live;
  const bars = all ? allSeries(pfs) : series(C);
  const d = q.data;
  const s = d?.summary;
  const tx = (d?.transactions ?? []).filter((t: any) => filter === "all" || t.kind === filter);
  return (
    <>
      <div className="toolbar"><h2 style={{ flex: 1 }}>Ví sàn</h2><span className="muted">Giao dịch trong khoảng</span><DateRange value={range} onChange={setRange} /></div>
      <PlatformTabs value={pf} onChange={setPf} platforms={live} />
      <Loading q={q} />
      {d && d.source !== "live" && <div className="notice">{PF_LABEL[pf]} chưa bật kết nối API (nguồn: {d.source}). Chỉ hiển thị giao dịch đã đồng bộ trước đó.</div>}
      {d && (
        <>
          <p className="muted" style={{ marginTop: 0 }}>
            {all ? <>Gộp ví {pfs.map((p) => PF_LABEL[p]).join(", ")} — số thật từ API từng sàn. Mỗi sàn một ví, chỉ Shopee trả số dư nên tab Tổng không cộng số dư.</>
              : <>Số thật từ API {PF_LABEL[pf]} (<code>{src.api}</code>). {src.note}</>}
            {d.coverage.rows > 0 && <> Dữ liệu có từ {new Date(d.coverage.from).toLocaleDateString("vi-VN")} · {num(d.coverage.rows)} giao dịch.</>}
          </p>
          <div className="grid kpis">
            <Kpi label={`Tiền vào (${num(s.money_in.count)} GD)`} value={vndK(s.money_in.total)} title={vnd(s.money_in.total)} />
            <Kpi label={`Tiền ra (${num(s.money_out.count)} GD)`} value={vndK(s.money_out.total)} title={vnd(s.money_out.total)} sub={all ? "Phí, QC, điều chỉnh" : src.out} />
            <Kpi label={`Rút về ngân hàng (${num(s.withdrawal.count)} GD)`} value={vndK(s.withdrawal.total)} title={vnd(s.withdrawal.total)} />
            {s.has_balance ? <>
              <Kpi label="Số dư đầu kỳ" value={vndK(s.opening_balance)} title={vnd(s.opening_balance)} />
              <Kpi label="Số dư cuối kỳ" value={vndK(s.closing_balance)} title={vnd(s.closing_balance)} sub={<>Thay đổi {vnd(s.net)}</>} />
            </> : <Kpi label="Chênh lệch vào − ra" value={vndK(s.net)} title={vnd(s.net)} sub={all ? "Gộp các sàn, không gồm số dư" : "Sàn không trả số dư qua API"} />}
          </div>
          <div className="grid cols-2">
            <Card title="Tiền vào / ra theo ngày" sub="Trên 0 = tiền vào ví, dưới 0 = tiền ra" right={<DateRange compact value={flow.range} onChange={flow.setRange} />}>
              <Loading q={flow.q} />
              {flow.q.data && <>
                {all ? <><PlatformLegend keys={pfs} /><p className="muted" style={{ margin: "-4px 0 8px", fontSize: 12 }}>Đậm = tiền vào · nhạt = tiền ra + rút</p></> : <Legend c={C} />}
                <ResponsiveContainer width="100%" height={260}>
                  <BarChart data={flow.q.data.daily} stackOffset="sign" margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barCategoryGap="20%">
                    <CartesianGrid vertical={false} />
                    <XAxis dataKey="day" tickFormatter={ddmm} minTickGap={16} tickLine={false} />
                    <YAxis tickFormatter={short} width={56} axisLine={false} tickLine={false} />
                    <ReferenceLine y={0} stroke="var(--axis)" />
                    <Tooltip content={<ChartTooltip fmt={vnd} labelFmt={ddmm} />} cursor={{ fill: "var(--grid)", opacity: 0.4 }} />
                    {bars.map((x) => (
                      <Bar isAnimationActive={false} key={x.key} dataKey={x.key} name={x.name} stackId="a" fill={x.fill} fillOpacity={x.opacity}
                        stroke="var(--surface)" strokeWidth={1} />
                    ))}
                  </BarChart>
                </ResponsiveContainer>
              </>}
            </Card>
            {all ? <Card title="Theo sàn" sub="Trong khoảng đã chọn">
              <Table<any> rows={d.by_platform} cols={[
                { key: "platform", label: "Sàn", left: true, fmt: pfCell },
                { key: "in", label: "Tiền vào", fmt: money },
                { key: "out", label: "Tiền ra", fmt: money },
                { key: "withdrawal", label: "Rút về NH", fmt: money },
                { key: "net", label: "Chênh lệch", fmt: money },
                { key: "count", label: "Số GD", fmt: num },
              ]} />
            </Card> :
            <Card title="Số dư ví cuối ngày" sub="Theo số dư API trả sau mỗi giao dịch" right={<DateRange compact value={bal.range} onChange={bal.setRange} />}>
              <Loading q={bal.q} />
              {bal.q.data && !bal.q.data.summary.has_balance && <p className="muted">{PF_LABEL[pf]} không cung cấp số dư ví qua API nên không vẽ được biểu đồ này.</p>}
              {bal.q.data?.summary.has_balance && (
                <ResponsiveContainer width="100%" height={284}>
                  <LineChart data={bal.q.data.daily} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                    <CartesianGrid vertical={false} />
                    <XAxis dataKey="day" tickFormatter={ddmm} minTickGap={16} tickLine={false} />
                    <YAxis tickFormatter={short} width={56} axisLine={false} tickLine={false} />
                    <Tooltip content={<ChartTooltip fmt={vnd} labelFmt={ddmm} />} />
                    <Line isAnimationActive={false} type="stepAfter" dataKey="balance" name="Số dư" stroke={C} strokeWidth={2} dot={false} connectNulls />
                  </LineChart>
                </ResponsiveContainer>
              )}
            </Card>}
          </div>
          <Card title="Theo loại giao dịch">
            <Table<any> rows={d.by_type} cols={[
              ...(all ? [{ key: "platform", label: "Sàn", left: true, fmt: pfCell } as Col<any>] : []),
              { key: "label", label: "Loại", left: true },
              { key: "group", label: "Nhóm", left: true },
              { key: "kind", label: "Chiều", left: true, fmt: (v) => KIND[v] ?? v },
              { key: "count", label: "Số GD", fmt: num },
              { key: "amount", label: "Số tiền", fmt: money },
            ]} />
          </Card>
          <Card title="Chi tiết giao dịch" sub={tx.length > MAX_ROWS ? `Hiển thị ${MAX_ROWS} / ${num(tx.length)} giao dịch mới nhất` : `${num(tx.length)} giao dịch`}
            right={<select value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Lọc chiều tiền">
              <option value="all">Tất cả</option><option value="in">Tiền vào</option><option value="out">Tiền ra</option><option value="withdrawal">Rút tiền</option>
            </select>}>
            <Table<any> rows={tx.slice(0, MAX_ROWS)} cols={[
              { key: "created_at", label: "Thời gian", left: true, fmt: dt },
              ...(all ? [{ key: "platform", label: "Sàn", left: true, fmt: pfCell } as Col<any>] : []),
              { key: "label", label: "Loại", left: true },
              { key: "group", label: "Nhóm", left: true },
              { key: "description", label: "Mô tả", left: true },
              { key: "order_id", label: "Mã đơn", left: true },
              { key: "status", label: "Trạng thái", left: true },
              { key: "amount", label: "Số tiền", fmt: money },
              ...(d.summary.has_balance ? [{ key: "balance_after", label: "Số dư sau GD", fmt: vnd } as Col<any>] : []),
            ]} />
          </Card>
        </>
      )}
    </>
  );
}
