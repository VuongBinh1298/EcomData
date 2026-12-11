import { useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, useApi } from "../api";
import { useAuth } from "../auth";
import DateRange, { fmtD } from "../components/DateRange";
import { Card, Kpi, Loading, Table } from "../components/ui";
import { PF_COLOR, PF_LABEL, ddmm, num, pct, short, vnd, vndK } from "../format";
import { useRangeQuery } from "../rangeQuery";

const ACTION_STYLE: Record<string, { cls: string; icon: string; color: string }> = {
  "Đẩy mạnh": { cls: "st-good", icon: "▲", color: "var(--good)" },
  "Tăng ngân sách": { cls: "st-good", icon: "▲", color: "var(--good)" },
  "Đầu tư tăng trưởng": { cls: "st-good", icon: "▲", color: "var(--good)" },
  "Duy trì / thu hoạch": { cls: "st-na", icon: "■", color: "var(--s1)" },
  "Giữ & tối ưu": { cls: "st-na", icon: "■", color: "var(--s1)" },
  "Chọn lọc": { cls: "st-na", icon: "■", color: "var(--s1)" },
  "Tối ưu giá / combo": { cls: "st-warn", icon: "◆", color: "var(--warning)" },
  "Sửa chất lượng / mô tả": { cls: "st-warn", icon: "◆", color: "var(--serious)" },
  "Đo lường": { cls: "st-warn", icon: "?", color: "var(--warning)" },
  "Thử nghiệm": { cls: "st-warn", icon: "?", color: "var(--warning)" },
  "Thu hẹp": { cls: "st-bad", icon: "▼", color: "var(--critical)" },
  "Giảm ngân sách": { cls: "st-bad", icon: "▼", color: "var(--critical)" },
  "Thu hoạch / giảm đầu tư": { cls: "st-bad", icon: "▼", color: "var(--critical)" },
};
const Act = ({ a }: { a: string }) => { const s = ACTION_STYLE[a] ?? ACTION_STYLE["Chọn lọc"]; return <span className={`status ${s.cls}`}><b aria-hidden>{s.icon}</b>{a}</span>; };
const CONF: Record<string, string> = { cao: "st-good", "trung bình": "st-na", thấp: "st-warn" };
const AREAS = ["Tất cả", "Ngân sách marketing", "Sản phẩm", "Kênh / thị trường", "Nội dung", "Khách hàng", "Lịch bán hàng", "Xu hướng thị trường", "Kế hoạch tháng"];

/** marginal ROAS vs break-even and target on one scale */
function RoasBullet({ r }: { r: any }) {
  const max = Math.max(r.roas_attributed ?? 0, r.target_roas ?? 0, r.marginal_roas ?? 0, r.breakeven_roas ?? 0, 1) * 1.15;
  const at = (v: number) => `${(v / max) * 100}%`;
  const color = r.marginal_roas == null ? "var(--axis)" : r.marginal_roas >= (r.target_roas ?? Infinity) ? "var(--good)" : r.marginal_roas >= r.breakeven_roas ? "var(--warning)" : "var(--critical)";
  return (
    <div style={{ position: "relative", height: 18, minWidth: 160 }} role="img"
      aria-label={`ROAS biên ${r.marginal_roas}, hoà vốn ${r.breakeven_roas}, mục tiêu ${r.target_roas}`}>
      <div style={{ position: "absolute", top: 7, left: 0, right: 0, height: 4, background: "var(--grid)", borderRadius: 2 }} />
      {r.marginal_roas != null && <div style={{ position: "absolute", top: 5, left: 0, width: at(r.marginal_roas), height: 8, background: color, borderRadius: 4 }} />}
      {r.breakeven_roas && <div title={`Hoà vốn ${r.breakeven_roas}`} style={{ position: "absolute", top: 0, left: at(r.breakeven_roas), width: 2, height: 18, background: "var(--ink)" }} />}
      {r.target_roas && <div title={`Mục tiêu ${r.target_roas}`} style={{ position: "absolute", top: 0, left: at(r.target_roas), width: 2, height: 18, background: "var(--ink-2)", opacity: .6 }} />}
    </div>
  );
}

function Recs({ recs }: { recs: any[] }) {
  const [area, setArea] = useState("Tất cả");
  const [all, setAll] = useState(false);
  const rows = recs.filter((r) => area === "Tất cả" || r.area === area);
  return (
    <Card title="Hành động ưu tiên" sub="Xếp theo tác động ước tính × độ tin cậy. Mỗi đề xuất ghi rõ phương pháp và số liệu dùng để suy ra.">
      <div className="chips" role="tablist">
        {AREAS.filter((a) => a === "Tất cả" || recs.some((r) => r.area === a)).map((a) => (
          <button key={a} role="tab" aria-selected={a === area} className={a === area ? "chip on" : "chip"} onClick={() => setArea(a)}>
            {a} <span className="muted">{a === "Tất cả" ? recs.length : recs.filter((r) => r.area === a).length}</span></button>))}
      </div>
      <ol className="recs">
        {(all ? rows : rows.slice(0, 8)).map((r) => (
          <li key={r.rank}>
            <div className="rank">{r.rank}</div>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div className="rec-top"><span className="area">{r.area}</span>
                <span className={`status ${CONF[r.confidence]}`}>Tin cậy {r.confidence}</span>
                {r.impact_month != null && <span className="impact" title={vnd(r.impact_month)}>≈ {r.impact_month >= 0 ? "+" : ""}{vndK(r.impact_month)}/tháng</span>}</div>
              <div className="title">{r.title}</div>
              <div className="detail">{r.detail}</div>
              <div className="todo">→ {r.action}</div>
              <div className="method">Phương pháp: {r.method}</div>
            </div>
          </li>))}
      </ol>
      {rows.length > 8 && <button onClick={() => setAll(!all)}>{all ? "Thu gọn" : `Xem thêm ${rows.length - 8} đề xuất`}</button>}
    </Card>
  );
}

function GeMatrix({ rows }: { rows: any[] }) {
  const cell = (v: number) => (v >= 2.34 ? 2 : v >= 1.67 ? 1 : 0);
  const label = [["Thu hoạch", "Thu hoạch", "Chọn lọc"], ["Thu hoạch", "Chọn lọc", "Đầu tư"], ["Chọn lọc", "Đầu tư", "Đầu tư"]];
  return (
    <div className="ge">
      <div className="ge-y">Sức hấp dẫn thị trường →</div>
      <div className="ge-grid">
        {[2, 1, 0].map((a) => [0, 1, 2].map((s) => (
          <div key={`${a}${s}`} className={`ge-cell ge-${label[a][s] === "Đầu tư" ? "inv" : label[a][s] === "Chọn lọc" ? "sel" : "har"}`}>
            <span className="muted">{label[a][s]}</span>
            {rows.filter((r) => cell(r.attractiveness) === a && cell(r.strength) === s).map((r) => (
              <span key={r.platform} className="ge-dot"><i style={{ background: PF_COLOR[r.platform] }} />{r.label}</span>))}
          </div>)))}
      </div>
      <div className="ge-x">Sức mạnh của shop trên kênh →</div>
    </div>
  );
}

function Sources({ isAdmin }: { isAdmin: boolean }) {
  const q = useApi<any>("/strategy/sources", { refetch: false });
  const qc = useQueryClient();
  const sync = useMutation({ mutationFn: () => api("/admin/tiktok-ads/sync", { method: "POST" }), onSuccess: () => qc.invalidateQueries() });
  const d = q.data;
  const r = (x: any) => (x?.rows ? `${num(x.rows)} dòng · ${fmtD(x.from)}→${fmtD(x.to)}` : "—");
  return (
    <Card title="Nguồn dữ liệu cho đề xuất" sub="Cái gì lấy được qua API, cái gì đang là mock/nhập tay, và cái gì không có API">
      <Loading q={q} />
      {d && <>
        <Table<any> rows={d.platforms} cols={[
          { key: "platform", label: "Sàn", left: true, fmt: (v) => PF_LABEL[v] },
          { key: "orders", label: "Đơn & đối soát", left: true, fmt: (v) => <span className={`status ${v === "live" ? "st-good" : "st-warn"}`}>{v === "live" ? "API" : v}</span> },
          { key: "traffic", label: "Traffic / phễu", left: true, fmt: r },
          { key: "products", label: "Giá · tồn kho · lượt xem", fmt: (v) => v ? `${v} SKU` : "—" },
          { key: "ads", label: "Ads (chi phí + doanh thu quy cho ads)", left: true, fmt: (v) => v.rows ? `${r(v)} · ${v.sources.join(", ")}` : "—" },
        ]} />
        <h4 style={{ margin: "14px 0 6px" }}>Dữ liệu thị trường</h4>
        <ul className="plain">
          {d.signals.map((s: any) => <li key={s.key}><b>{s.key}</b> — {s.source} <span className="muted">({new Date(s.fetched_at).toLocaleDateString("vi-VN")})</span></li>)}
        </ul>
        <div className="notice" style={{ marginTop: 12 }}>
          <b>Không có API công khai:</b> quy mô & tăng trưởng thị trường theo từng ngành hàng con, thị phần và giá đối thủ
          (Shopee/TikTok Shop/Lazada đều không mở). Nguồn chuẩn hoá phổ biến ở VN là Metric.vn / YouNet ECI (trả phí, có xuất dữ liệu) —
          hiện app dùng số công khai từ báo cáo Metric, admin cập nhật thủ công.
          Phân tách nguồn doanh thu (LIVE/Video/Thẻ) chỉ có trên TikTok (Analytics API); Shopee/Lazada không có.
        </div>
        {isAdmin && <div style={{ marginTop: 10, display: "flex", gap: 10, alignItems: "center" }}>
          <button disabled={!d.tiktok_ads_api || sync.isPending} onClick={() => sync.mutate()}>Đồng bộ TikTok Ads ngay</button>
          {!d.tiktok_ads_api && <span className="muted">Chưa có Marketing API token — nhập ở Cấu hình & API key → TikTok Ads</span>}
          {sync.error && <span className="error">{(sync.error as any).message}</span>}
        </div>}
      </>}
    </Card>
  );
}

export default function Strategy() {
  const { user } = useAuth();
  const { range, setRange, q } = useRangeQuery<any>("/strategy", "90");
  const d = q.data;
  const scatter = useMemo(() => (d?.portfolio ?? []).filter((p: any) => p.growth != null).map((p: any) => ({ ...p, x: p.growth * 100, y: p.margin * 100 })), [d]);
  const actions = [...new Set(scatter.map((p: any) => p.action))] as string[];
  return (
    <>
      <div className="toolbar"><h2 style={{ flex: 1 }}>Đề xuất chiến lược</h2><span className="muted">Dữ liệu phân tích</span><DateRange value={range} onChange={setRange} /></div>
      <Loading q={q} />
      {d && <>
        <div className="notice">Đề xuất tính lại sau mỗi lần sync. Đơn Shopee/Lazada và traffic đang là dữ liệu mock/sandbox; chi phí ads TikTok là số thật đã import. Hãy coi các con số là minh hoạ cho phương pháp cho tới khi kết nối API production.</div>
        <Recs recs={d.recommendations} />

        <Card title="Phân bổ ngân sách marketing" sub="Hoà vốn ROAS = 1 / biên đóng góp trước ads; mục tiêu = 1 / (biên − biên ròng mong muốn). Thanh màu = ROAS biên; vạch đậm = hoà vốn, vạch nhạt = mục tiêu.">
          <Table<any> rows={d.budget} cols={[
            { key: "label", label: "Kênh", left: true },
            { key: "cm_rate", label: "Biên đóng góp", fmt: (v) => pct(v) },
            { key: "avg_daily_spend", label: "Ads/ngày", fmt: vndK },
            { key: "tacos", label: "Ads/GMV", fmt: (v) => pct(v, 1) },
            { key: "roas_attributed", label: "ROAS (quy cho ads)" },
            { key: "breakeven_roas", label: "Hoà vốn" },
            { key: "target_roas", label: "Mục tiêu" },
            { key: "marginal_roas", label: "ROAS biên", fmt: (v, r) => <span title={r.marginal_method}>{v ?? "–"}</span> },
            { key: "platform", label: "", fmt: (_v, r) => <RoasBullet r={r} /> },
            { key: "action", label: "Hành động", left: true, fmt: (v) => <Act a={v} /> },
            { key: "recommended_daily", label: "Đề xuất/ngày", fmt: vndK },
            { key: "inc_profit_month", label: "Δ lợi nhuận/tháng", fmt: (v) => v == null ? "–" : <span className={v < 0 ? "neg" : ""}>{vndK(v)}</span> },
          ]} />
          {d.budget.filter((b: any) => b.platform_recommendation).map((b: any) => (
            <p key={b.platform} className="sub" style={{ marginTop: 8 }}>
              TikTok GMV Max gợi ý ({b.platform_recommendation.as_of}): ngân sách {vndK(b.platform_recommendation.daily_budget)}/ngày, ROAS target {b.platform_recommendation.roas_target}
              {" "}— so với hoà vốn {b.breakeven_roas} của shop{b.platform_recommendation.roas_target < b.breakeven_roas ? " → đặt theo gợi ý này sẽ lỗ trên phần chi thêm." : "."}
            </p>))}
        </Card>

        <div className="grid cols-2">
          <Card title="Ma trận sản phẩm" sub="Trục ngang: tăng trưởng GMV so với kỳ trước · trục dọc: biên lợi nhuận · kích thước: GMV">
            <div className="legend">{actions.map((a) => <span key={a}><i style={{ background: (ACTION_STYLE[a] ?? ACTION_STYLE["Chọn lọc"]).color }} />{(ACTION_STYLE[a] ?? ACTION_STYLE["Chọn lọc"]).icon} {a}</span>)}</div>
            <ResponsiveContainer width="100%" height={300}>
              <ScatterChart margin={{ top: 10, right: 16, bottom: 10, left: 0 }}>
                <CartesianGrid />
                <XAxis type="number" dataKey="x" name="Tăng trưởng" unit="%" tickLine={false} />
                <YAxis type="number" dataKey="y" name="Biên" unit="%" width={48} tickLine={false} axisLine={false} />
                <ZAxis type="number" dataKey="gmv" range={[60, 600]} />
                <ReferenceLine x={0} stroke="var(--axis)" /><ReferenceLine y={0} stroke="var(--axis)" />
                <Tooltip cursor={false} content={({ active, payload }: any) => active && payload?.length ? (() => { const p = payload[0].payload; return (
                  <div className="tooltip"><b>{p.sku} · {p.name}</b>
                    <div className="row"><span>Hành động</span><span>{p.action}</span></div>
                    <div className="row"><span>GMV</span><span>{vnd(p.gmv)}</span></div>
                    <div className="row"><span>Tăng trưởng</span><span>{pct(p.growth)}</span></div>
                    <div className="row"><span>Biên</span><span>{pct(p.margin, 1)}</span></div>
                    {p.days_cover != null && <div className="row"><span>Đủ hàng</span><span>{num(p.days_cover)} ngày</span></div>}</div>); })() : null} />
                <Scatter data={scatter} isAnimationActive={false}>
                  {scatter.map((p: any) => <Cell key={p.sku} fill={(ACTION_STYLE[p.action] ?? ACTION_STYLE["Chọn lọc"]).color} stroke="var(--surface)" strokeWidth={2} />)}
                </Scatter>
              </ScatterChart>
            </ResponsiveContainer>
          </Card>
          <Card title="Kênh bán — ma trận GE-McKinsey (rút gọn)" sub="Hấp dẫn = tăng trưởng thị trường (Metric) 50% + biên đóng góp 30% + tốc độ tiền về 20%. Sức mạnh = tăng trưởng của shop 50% + tỷ trọng 50%.">
            <GeMatrix rows={d.channels} />
            <Table<any> rows={d.channels} cols={[
              { key: "label", label: "Kênh", left: true },
              { key: "growth", label: "Shop tăng", fmt: (v) => pct(v) },
              { key: "market_growth", label: "Thị trường tăng", fmt: (v) => pct(v) },
              { key: "market_share", label: "Thị phần sàn", fmt: (v) => pct(v) },
              { key: "share", label: "Tỷ trọng shop", fmt: (v) => pct(v) },
              { key: "box", label: "Kết luận", left: true, fmt: (v) => <Act a={v} /> },
            ]} />
          </Card>
        </div>

        <Card title="Danh mục sản phẩm — việc cần làm" sub="Ưu tiên theo ICE (Impact × Confidence × Ease, thang 1–10). Ngày đủ hàng = tồn kho / nhu cầu dự báo mỗi ngày.">
          <Table<any> rows={d.portfolio} initialSort="priority" cols={[
            { key: "sku", label: "SKU", left: true },
            { key: "name", label: "Sản phẩm", left: true },
            { key: "action", label: "Hành động", left: true, fmt: (v) => <Act a={v} /> },
            { key: "abc", label: "ABC" }, { key: "bcg", label: "BCG", left: true },
            { key: "gmv", label: "GMV", fmt: vndK },
            { key: "margin", label: "Biên", fmt: (v) => <span className={v < 0 ? "neg" : ""}>{pct(v, 1)}</span> },
            { key: "growth", label: "Tăng", fmt: (v) => pct(v) },
            { key: "days_cover", label: "Đủ hàng (ngày)", fmt: (v) => v == null ? "–" : <span className={v < 14 ? "neg" : ""}>{num(v)}</span> },
            { key: "cvr", label: "CVR lượt xem", fmt: (v) => pct(v, 1) },
            { key: "priority", label: "ICE", fmt: (v, r) => <span title={`I${r.ice.impact} × C${r.ice.confidence} × E${r.ice.ease}`}>{v}</span> },
            { key: "move", label: "Gợi ý", left: true, fmt: (v, r) => <span style={{ whiteSpace: "normal", display: "block", minWidth: 260 }}>{v}{r.notes.length ? <><br /><span className="neg">{r.notes.join(" · ")}</span></> : null}</span> },
          ]} />
        </Card>

        <div className="grid cols-2">
          <Card title="Mix nội dung & phễu chuyển đổi" sub="TikTok: theo nguồn LIVE / Video / Thẻ sản phẩm (Analytics API). CVR = người mua / người xem trang; GPM = GMV / 1.000 lượt hiển thị.">
            <Table<any> rows={d.content_mix} cols={[
              { key: "platform", label: "Sàn", left: true, fmt: (v) => PF_LABEL[v] },
              { key: "label", label: "Nguồn", left: true },
              { key: "share", label: "Tỷ trọng GMV", fmt: (v) => pct(v) },
              { key: "plan_share", label: "Kế hoạch", fmt: (v) => pct(v) },
              { key: "share_change", label: "Xu hướng", fmt: (v) => <span className={v < 0 ? "neg" : ""}>{v > 0 ? "+" : ""}{(v * 100).toFixed(1)} đ%</span> },
              { key: "cvr", label: "CVR", fmt: (v) => pct(v, 1) },
              { key: "ctr", label: "Xem trang / hiển thị", fmt: (v) => pct(v, 1) },
              { key: "gpm", label: "GPM", fmt: (v) => vndK(v) },
            ]} />
          </Card>
          <Card title="Kinh tế khách hàng" sub="CLV = lợi nhuận đóng góp 12 tháng / khách. CAC tối đa theo quy tắc LTV:CAC ≥ 3.">
            <div className="grid kpis secondary two">
              <Kpi label="CLV (đóng góp 12 th)" value={vndK(d.customers.clv_contribution)} />
              <Kpi label="CAC pha trộn (30 ngày)" value={vndK(d.customers.blended_cac)} />
              <Kpi label="CAC tối đa" value={vndK(d.customers.max_cac)} />
              <Kpi label="LTV : CAC" value={d.customers.ltv_cac ? `${d.customers.ltv_cac} : 1` : "–"} status={d.customers.ltv_cac >= 3 ? "" : "neg-bg"} />
              <Kpi label="Tỷ lệ mua lại" value={pct(d.customers.repeat_rate)} />
              <Kpi label="Khách 'At risk'" value={num(d.customers.at_risk)} />
            </div>
          </Card>
        </div>

        <div className="grid cols-2">
          <Card title="Mùa vụ & lịch sự kiện" sub={`Chỉ số từ lịch sử 12 tháng của shop: ngày đôi ×${d.seasonality.uplift.double_day}, ngày lương ×${d.seasonality.uplift.payday} so với ngày thường`}>
            <ResponsiveContainer width="100%" height={150}>
              <BarChart data={d.seasonality.weekday} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid vertical={false} />
                <XAxis dataKey="day" tickLine={false} /><YAxis width={36} domain={[0, "auto"]} axisLine={false} tickLine={false} />
                <ReferenceLine y={1} stroke="var(--axis)" strokeDasharray="4 3" />
                <Tooltip cursor={{ fill: "var(--grid)", opacity: .4 }} content={({ active, payload }: any) => active && payload?.length ? <div className="tooltip"><b>{payload[0].payload.day}</b><div className="row"><span>Chỉ số</span><span>×{payload[0].value}</span></div></div> : null} />
                <Bar dataKey="index" fill="var(--s1)" radius={4} maxBarSize={28} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
            <Table<any> rows={d.seasonality.events} cols={[
              { key: "date", label: "Ngày", left: true, fmt: ddmm },
              { key: "name", label: "Sự kiện", left: true },
              { key: "days_to", label: "Còn (ngày)" },
              { key: "uplift", label: "Doanh số ×", fmt: (v) => `×${v}` },
              { key: "prep_from", label: "Chuẩn bị từ", fmt: ddmm },
            ]} />
          </Card>
          <Card title="Xu hướng thị trường (TikTok VN)" sub={d.trends.as_of ? `Hashtag thịnh hành ngành ${d.trends.category}, 30 ngày · cập nhật ${d.trends.as_of} · lọc theo từ khoá danh mục của shop` : "Chưa có dữ liệu"}>
            <Table<any> rows={d.trends.hashtags} cols={[
              { key: "rank", label: "Hạng", left: true },
              { key: "hashtag", label: "Hashtag", left: true, fmt: (v) => `#${v}` },
              { key: "views", label: "Lượt xem", fmt: (v) => short(v) },
              { key: "posts", label: "Bài đăng", fmt: num },
              { key: "rank_change", label: "Biến động", fmt: (v) => v === "NEW" ? <span className="status st-good">MỚI</span> : Number(v) > 0 ? `▲ ${v}` : Number(v) < 0 ? `▼ ${-v}` : "–" },
              { key: "matched", label: "Khớp từ khoá", left: true, fmt: (v) => v.join(", ") },
            ]} />
          </Card>
        </div>
      </>}
      <Sources isAdmin={user?.role === "admin"} />
    </>
  );
}
