import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "../api";
import DateRange, { fmtD } from "../components/DateRange";
import { useRangeQuery } from "../rangeQuery";
import { Card, ChartTooltip, Kpi, Loading, PlatformLegend, PlatformTabs, Table, useLivePlatforms } from "../components/ui";
import { PF_COLOR, PF_LABEL, ddmm, num, short, vnd, vndK } from "../format";

type Cell = { amount: number; items: number; estimated: boolean; methods: string[] } | null;
const MAX_ROWS = 500;
const dt = (v?: string | null) => (v ? new Date(v).toLocaleString("vi-VN", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "–");
// Ghi rõ nguồn từng sàn (quy tắc 11/13: không trình bày ước tính như số thật)
const SOURCE: Record<string, string> = {
  shopee: "Số dư = current_balance của giao dịch ví cuối · Chưa về ví = payment/get_income_detail (Pending), khớp get_income_overview.",
  tiktok: "Số dư ≈ tổng SETTLE sau lần rút gần nhất (API không trả số dư; mỗi lần rút đúng bằng tổng đó) · Chưa về ví = finance/orders/unsettled (ước tính của TikTok sau phí).",
  lazada: "Số dư = các dòng giao dịch Not Paid (đã ghi nhận, chờ kỳ trả) · Chưa về ví = đơn chưa có giao dịch tài chính, ước tính trước phí (Lazada không có API tiền chờ).",
};

function Amount({ c }: { c: Cell }) {
  if (!c) return <span className="muted">–</span>;
  return (
    <span title={c.methods.join("\n") || undefined}>
      {c.estimated && <span className="muted" title="Ước tính">~</span>}{vnd(c.amount)}
      {c.items > 0 && <span className="muted"> · {num(c.items)}</span>}
    </span>
  );
}

export default function Money() {
  const live = useLivePlatforms();
  const [pf, setPf] = useState("all");
  const all = pf === "all";
  const snap = useApi<any>(`/money?platform=${pf}`);
  const hist = useRangeQuery<any>("/money", "30", `&platform=${pf}`);
  const [stage, setStage] = useState("all");
  const d = snap.data;
  const pfs: string[] = d?.platforms ?? [];
  const items = (d?.items ?? []).filter((r: any) => stage === "all" || r.stage === stage);
  const bars = (d?.matrix ?? []).map((r: any) => ({ label: r.label, ...Object.fromEntries(pfs.map((p) => [p, r[p]?.amount ?? 0])) }));
  return (
    <>
      <div className="toolbar"><h2 style={{ flex: 1 }}>Dòng tiền tổng</h2>
        {d && <span className="muted">Ảnh chụp lúc sync gần nhất: {pfs.map((p) => `${PF_LABEL[p]} ${dt(d.fetched_at[p])}`).join(" · ")}</span>}
      </div>
      <PlatformTabs value={pf} onChange={(v) => { setPf(v); setStage("all"); }} platforms={live} />
      <Loading q={snap} />
      {d && pfs.length === 0 && <p className="muted">Chưa có sàn nào kết nối API.</p>}
      {d && pfs.length > 0 && (
        <>
          <p className="muted" style={{ marginTop: 0 }}>
            Tiền của shop đang nằm ở sàn = tiền trong ví sàn + tiền đang chạy trong luồng đơn (chờ giao, đang giao, chờ hoàn tất, trả hàng/tranh chấp) chưa về ví.
            Dấu <b>~</b> = ước tính. Di chuột vào số để xem cách tính.
          </p>
          <div className="grid kpis">
            <Kpi label={all ? "Tổng tiền đang ở sàn" : `Tiền đang ở ${PF_LABEL[pf]}`} value={vndK(d.summary.total)} title={vnd(d.summary.total)} />
            <Kpi label="Trong ví / số dư sàn" value={vndK(d.summary.wallet)} title={vnd(d.summary.wallet)} />
            <Kpi label="Trong luồng đơn, chưa về ví" value={vndK(d.summary.in_flow)} title={vnd(d.summary.in_flow)} />
            {all && pfs.map((p) => {
              const b = d.summary.by_platform[p];
              return <Kpi key={p} label={PF_LABEL[p]} value={vndK(b.total)} title={vnd(b.total)} sub={<>Ví {vndK(b.wallet)} · luồng đơn {vndK(b.in_flow)}</>} />;
            })}
          </div>
          <Card title={all ? "Theo giai đoạn × sàn" : "Theo giai đoạn"} sub="Số tiền · số đơn/giao dịch">
            <div className="scroll">
              <table>
                <thead><tr><th className="l">Giai đoạn</th>{pfs.map((p) => <th key={p}>{PF_LABEL[p]}</th>)}{all && <th>Tổng</th>}</tr></thead>
                <tbody>
                  {d.matrix.map((r: any) => (
                    <tr key={r.stage}>
                      <td className="l">{r.label}{!r.in_flow && <span className="muted"> (đã ở ví)</span>}</td>
                      {pfs.map((p) => <td key={p}><Amount c={r[p]} /></td>)}
                      {all && <td><b>{vnd(r.total)}</b></td>}
                    </tr>
                  ))}
                  <tr>
                    <td className="l"><b>Tổng</b></td>
                    {pfs.map((p) => <td key={p}><b>{vnd(d.summary.by_platform[p].total)}</b></td>)}
                    {all && <td><b>{vnd(d.summary.total)}</b></td>}
                  </tr>
                </tbody>
              </table>
            </div>
          </Card>
          <div className="grid cols-2">
            <Card title="Tiền theo giai đoạn" sub={all ? "Ảnh chụp hiện tại, chồng theo sàn" : "Ảnh chụp hiện tại"}>
              {pfs.length > 1 && <PlatformLegend keys={pfs} />}
              <ResponsiveContainer width="100%" height={Math.max(200, bars.length * 44)}>
                <BarChart data={bars} layout="vertical" margin={{ top: 4, right: 16, left: 0, bottom: 0 }} barCategoryGap="25%">
                  <CartesianGrid horizontal={false} />
                  <XAxis type="number" tickFormatter={short} axisLine={false} tickLine={false} />
                  <YAxis type="category" dataKey="label" width={210} tickLine={false} axisLine={false} tick={{ fontSize: 12 }} />
                  <Tooltip content={<ChartTooltip fmt={vnd} />} cursor={{ fill: "var(--grid)", opacity: 0.4 }} />
                  {pfs.map((p, i) => (
                    <Bar isAnimationActive={false} key={p} dataKey={p} stackId="a" fill={PF_COLOR[p]} stroke="var(--surface)" strokeWidth={1}
                      radius={i === pfs.length - 1 ? [0, 4, 4, 0] : 0} />
                  ))}
                </BarChart>
              </ResponsiveContainer>
            </Card>
            <Card title={all ? "Tổng tiền đang ở sàn theo ngày" : `Tiền đang ở ${PF_LABEL[pf]} theo ngày`} sub="Chốt theo lượt sync cuối mỗi ngày (bắt đầu lưu từ 16/12/2026)"
              right={<DateRange compact value={hist.range} onChange={hist.setRange} />}>
              <Loading q={hist.q} />
              {hist.q.data && (hist.q.data.history.length === 0 ? <p className="muted">Chưa có dữ liệu chốt trong khoảng này.</p> : <>
                {pfs.length > 1 && <PlatformLegend keys={pfs} />}
                <ResponsiveContainer width="100%" height={240}>
                  <BarChart data={hist.q.data.history} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barCategoryGap="20%">
                    <CartesianGrid vertical={false} />
                    <XAxis dataKey="day" tickFormatter={ddmm} minTickGap={16} tickLine={false} />
                    <YAxis tickFormatter={short} width={56} axisLine={false} tickLine={false} />
                    <Tooltip content={<ChartTooltip fmt={vnd} labelFmt={ddmm} />} cursor={{ fill: "var(--grid)", opacity: 0.4 }} />
                    {pfs.map((p, i) => (
                      <Bar isAnimationActive={false} key={p} dataKey={p} stackId="a" fill={PF_COLOR[p]} stroke="var(--surface)" strokeWidth={1}
                        radius={i === pfs.length - 1 ? [4, 4, 0, 0] : 0} />
                    ))}
                  </BarChart>
                </ResponsiveContainer>
              </>)}
            </Card>
          </div>
          <Card title="Đơn chưa về ví" sub={`${items.length > MAX_ROWS ? `Hiển thị ${MAX_ROWS} / ` : ""}${num(items.length)} dòng · lâu nhất trước`}
            right={<select value={stage} onChange={(e) => setStage(e.target.value)} aria-label="Lọc giai đoạn">
              <option value="all">Tất cả giai đoạn</option>
              {d.matrix.filter((r: any) => r.in_flow).map((r: any) => <option key={r.stage} value={r.stage}>{r.label}</option>)}
            </select>}>
            <Table<any> rows={items.slice(0, MAX_ROWS)} cols={[
              ...(all ? [{ key: "platform", label: "Sàn", left: true, fmt: (v: string) => PF_LABEL[v] ?? v }] : []),
              { key: "order_id", label: "Mã đơn", left: true },
              { key: "stage_label", label: "Giai đoạn", left: true },
              { key: "api_status", label: "Trạng thái sàn trả", left: true, fmt: (v) => v || <span className="muted">–</span> },
              { key: "order_status", label: "Trạng thái đơn", left: true },
              { key: "amount", label: "Số tiền", fmt: (v, r) => <>{r.estimated && <span className="muted" title="Ước tính trước phí">~</span>}<span className={v < 0 ? "neg" : ""}>{vnd(v)}</span></> },
              { key: "order_created_at", label: "Ngày đặt", fmt: (v) => (v ? fmtD(new Date(v).toLocaleDateString("sv-SE")) : "–") },
              { key: "age_days", label: "Số ngày", fmt: (v) => (v == null ? "–" : num(v)) },
            ]} />
          </Card>
          <Card title="Nguồn số liệu">
            <ul style={{ margin: 0, paddingLeft: 18 }}>
              {pfs.map((p) => <li key={p}><b>{PF_LABEL[p]}:</b> {SOURCE[p]}</li>)}
            </ul>
          </Card>
        </>
      )}
    </>
  );
}
