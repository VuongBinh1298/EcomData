import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import DateRange from "../components/DateRange";
import { useRangeQuery } from "../rangeQuery";
import { Card, Loading, Table } from "../components/ui";
import { num, pct, short, vnd } from "../format";

const BCG_HINT: Record<string, string> = {
  Star: "Đầu tư thêm: quảng cáo, đảm bảo tồn kho",
  "Cash cow": "Giữ giá, tối ưu biên lợi nhuận",
  "Question mark": "Thử nghiệm ads/KOC để đẩy lên Star",
  Dog: "Cân nhắc xả hàng / ngưng bán / combo",
};

export default function Products() {
  const t = useRangeQuery<any[]>("/products", "30");
  const c = useRangeQuery<any[]>("/products", "30");
  const q = t.q;
  const rows = q.data ?? [];
  const chart = [...(c.q.data ?? [])].sort((a, b) => b.profit - a.profit);
  return (
    <>
      <div className="toolbar"><h2>Hiệu suất sản phẩm</h2></div>
      <Loading q={q} />
      {rows.length > 0 && (
        <>
          <Card title="Lợi nhuận theo SKU" sub="Sau phí sàn, voucher shop, phí ship shop chịu và giá vốn. Cột đỏ = đang lỗ." right={<DateRange compact value={c.range} onChange={c.setRange} />}>
            <ResponsiveContainer width="100%" height={Math.max(220, chart.length * 26)}>
              <BarChart data={chart} layout="vertical" margin={{ left: 10, right: 30 }} barCategoryGap={2}>
                <CartesianGrid horizontal={false} />
                <XAxis type="number" tickFormatter={short} axisLine={false} tickLine={false} />
                <YAxis type="category" dataKey="sku" width={60} tickLine={false} />
                <ReferenceLine x={0} />
                <Tooltip cursor={{ fill: "var(--grid)", opacity: 0.4 }} content={({ active, payload }: any) => active && payload?.length ? (
                  <div className="tooltip"><b>{payload[0].payload.sku} · {payload[0].payload.name}</b>
                    <div className="row"><span>Lợi nhuận</span><span>{vnd(payload[0].value)}</span></div>
                    <div className="row"><span>Biên</span><span>{pct(payload[0].payload.margin)}</span></div></div>) : null} />
                <Bar isAnimationActive={false} dataKey="profit" radius={4} maxBarSize={18}>
                  {chart.map((r) => <Cell key={r.sku} fill={r.profit < 0 ? "var(--critical)" : "var(--s1)"} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </Card>
          <Card title="Bảng chi tiết" sub="ABC: A = nhóm tạo 80% doanh thu thuần · BCG: thị phần GMV × tăng trưởng so với kỳ trước cùng độ dài" right={<DateRange compact value={t.range} onChange={t.setRange} />}>
            <Table rows={rows} initialSort="net_revenue" cols={[
              { key: "sku", label: "SKU", left: true },
              { key: "name", label: "Sản phẩm", left: true },
              { key: "abc", label: "ABC", fmt: (v) => <span className="badge">{v}</span> },
              { key: "bcg", label: "BCG", fmt: (v) => <span title={BCG_HINT[v]}>{v}</span> },
              { key: "gmv", label: "GMV", fmt: vnd },
              { key: "growth", label: "Tăng trưởng", fmt: (v) => <span className={v < 0 ? "neg" : ""}>{pct(v)}</span> },
              { key: "qty", label: "SL bán", fmt: num },
              { key: "orders", label: "Đơn", fmt: num },
              { key: "avg_price", label: "Giá TB", fmt: vnd },
              { key: "net_revenue", label: "DT thuần", fmt: vnd },
              { key: "cogs", label: "Giá vốn", fmt: (v, r) => r.missing_cost ? <span className="neg">chưa nhập</span> : vnd(v) },
              { key: "commission", label: "Hoa hồng", fmt: vnd },
              { key: "profit", label: "Lợi nhuận", fmt: (v) => <span className={v < 0 ? "neg" : ""}>{vnd(v)}</span> },
              { key: "margin", label: "Biên", fmt: (v) => <span className={v < 0 ? "neg" : ""}>{pct(v)}</span> },
              { key: "cancel_rate", label: "Huỷ", fmt: (v) => pct(v) },
              { key: "return_rate", label: "Hoàn", fmt: (v) => pct(v) },
              { key: "gmv_tiktok", label: "TikTok", fmt: vnd },
              { key: "gmv_shopee", label: "Shopee", fmt: vnd },
              { key: "gmv_lazada", label: "Lazada", fmt: vnd },
            ]} />
          </Card>
        </>
      )}
    </>
  );
}
