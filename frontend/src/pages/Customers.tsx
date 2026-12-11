import DateRange from "../components/DateRange";
import { useRangeQuery } from "../rangeQuery";
import { Card, Kpi, Loading, Table } from "../components/ui";
import { num, pct, vnd } from "../format";

const ACTION: Record<string, string> = {
  Champions: "Ưu đãi VIP, mời review / affiliate",
  Loyal: "Upsell sản phẩm giá trị cao, combo",
  New: "Chăm sóc sau mua, voucher mua lần 2",
  Promising: "Gợi ý sản phẩm liên quan",
  "At risk": "Voucher win-back, nhắc qua chat sàn",
  Hibernating: "Chỉ tiếp cận trong đợt sale lớn",
};

export default function Customers() {
  const { range, setRange, q } = useRangeQuery<any>("/customers/rfm", "year");
  const d = q.data;
  return (
    <>
      <div className="toolbar"><h2 style={{ flex: 1 }}>Phân khúc khách hàng (RFM)</h2><span className="muted">Theo buyer id của từng sàn</span><DateRange value={range} onChange={setRange} /></div>
      <Loading q={q} />
      {d && (
        <>
          <div className="grid kpis">
            <Kpi label="Khách hàng" value={num(d.customers)} />
            <Kpi label="Tỷ lệ mua lại" value={pct(d.repeat_rate)} />
          </div>
          <Card title="Phân khúc" sub="R = mua gần đây, F = tần suất, M = giá trị (thang 1–5 theo phân vị)">
            <Table rows={d.segments.map((s: any) => ({ ...s, action: ACTION[s.segment] }))} cols={[
              { key: "segment", label: "Phân khúc", left: true },
              { key: "customers", label: "Số khách", fmt: num },
              { key: "revenue", label: "Doanh thu", fmt: vnd },
              { key: "avg_orders", label: "Đơn TB" },
              { key: "avg_recency", label: "Ngày từ lần mua cuối", fmt: num },
              { key: "action", label: "Hành động gợi ý", left: true },
            ]} />
          </Card>
        </>
      )}
    </>
  );
}
