import { Fragment, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import DateRange, { fmtD, qs } from "../components/DateRange";
import { api, useApi } from "../api";
import { useRangeQuery } from "../rangeQuery";
import { Card, ChartTooltip, Insight, Kpi, Loading, Table } from "../components/ui";
import { ddmm, num, pct, short, vnd, vndK } from "../format";

// Mỗi channel là một màn riêng: không gộp chi, doanh thu, ROAS giữa GMV Max và BASIC.
const CHANNELS = [
  { key: "tiktok_gmvmax", label: "TikTok GMV Max", color: "var(--s1)", off: false, bd: "gmvmax" },
  { key: "tiktok_basic", label: "TikTok BASIC", color: "var(--s2)", off: false, bd: "basic" },
  { key: "shopee", label: "Shopee", color: "var(--s2)", off: true, bd: "" },
  { key: "lazada", label: "Lazada", color: "var(--s3)", off: true, bd: "" },
];
const x2 = (v: number | null | undefined) => (v == null ? "–" : `${v.toLocaleString("vi-VN")}x`);
const money = (v: number | null | undefined) => (v == null ? "–" : vnd(v));
const cnt = (v: number | null | undefined) => (v == null ? "–" : num(v));
const p2 = (v: number | null | undefined) => (v == null ? "–" : pct(v, 2));
const p1 = (v: number | null | undefined) => (v == null ? "–" : pct(v, 1));
const FMT: Record<string, (v: any) => string> = {
  spend: money, revenue: money, roas: x2, impressions: cnt, clicks: cnt, ctr: p2, cpc: money,
  conversions: cnt, cpa: money, orders: cnt, video_views: cnt, hook_rate: p1, hold_rate_6s: p1,
};
const chg = (v: number | null | undefined) => (v == null ? "–" : `${v > 0 ? "+" : ""}${(v * 100).toFixed(1)}%`);
const dt = (s: string) => new Date(s).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
const KIND: Record<string, string> = { alert: "Cảnh báo", report: "Báo cáo 2 ngày" };
const LEVEL: Record<string, string> = { danger: "Nghiêm trọng", warning: "Cảnh báo", success: "Tích cực", info: "Thông tin" };
const STATUS_OK = new Set(["đạt", "ổn"]);

const GM_COLS = [
  { key: "spend", label: "Chi", fmt: money }, { key: "revenue", label: "Doanh thu", fmt: money },
  { key: "roas", label: "ROAS", fmt: x2 }, { key: "orders", label: "Đơn", fmt: cnt },
];
const BASIC_COLS = [
  { key: "spend", label: "Chi", fmt: money }, { key: "impressions", label: "Impressions", fmt: cnt },
  { key: "clicks", label: "Clicks", fmt: cnt }, { key: "ctr", label: "CTR", fmt: p2 }, { key: "cpc", label: "CPC", fmt: money },
  { key: "conversions", label: "Chuyển đổi", fmt: cnt },
  { key: "hook_rate", label: "Xem 2s", fmt: p1 }, { key: "hold_rate_6s", label: "Xem 6s", fmt: p1 },
];
// Video GMV Max: chỉ các trường API trả về (gmv_max/report cấp item_id)
const GM_VIDEO_COLS = [
  { key: "spend", label: "Chi", fmt: money }, { key: "revenue", label: "Doanh thu", fmt: money },
  { key: "roas", label: "ROI", fmt: x2 }, { key: "orders", label: "Đơn", fmt: cnt },
  { key: "cost_per_order", label: "Chi/đơn", fmt: money },
  { key: "impressions", label: "Impr. sản phẩm", fmt: cnt }, { key: "clicks", label: "Click sản phẩm", fmt: cnt },
  { key: "click_rate", label: "CTR sản phẩm", fmt: p2 }, { key: "view_2s", label: "Xem 2s", fmt: p1 },
  { key: "view_6s", label: "Xem 6s", fmt: p1 }, { key: "view_p100", label: "Xem hết", fmt: p1 },
];

/** Bảng campaign → video (ad). Bấm ▸ để mở danh sách video của campaign. */
function PerfTable({ rows, isGm }: { rows: any[]; isGm: boolean }) {
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const cols = isGm ? GM_COLS : BASIC_COLS;
  const vcols = isGm ? GM_VIDEO_COLS : BASIC_COLS;
  return (
    <div className="scroll" style={{ maxHeight: 520 }}>
      <table>
        <thead><tr>
          <th className="l">{isGm ? "Campaign / video" : "Campaign / video"}</th><th className="l">Trạng thái</th>
          {cols.map((c) => <th key={c.key}>{c.label}</th>)}
        </tr></thead>
        <tbody>
          {rows.map((c) => {
            const isOpen = !!open[c.campaign_id];
            const hasVideos = c.videos?.length > 0;
            return (
              <Fragment key={c.campaign_id}>
                <tr>
                  <td className="l" style={{ fontWeight: 600 }}>
                    {hasVideos ? (
                      <button style={{ background: "none", border: 0, color: "inherit", cursor: "pointer", padding: 0, font: "inherit" }}
                        onClick={() => setOpen({ ...open, [c.campaign_id]: !isOpen })} aria-expanded={isOpen}>
                        {isOpen ? "▾" : "▸"} {c.name}
                      </button>
                    ) : c.name}
                    <span className="muted" style={{ fontWeight: 400 }}> {hasVideos ? `· ${c.videos.length} video` : ""}</span>
                  </td>
                  <td className="l"><span className="badge" style={{ color: STATUS_OK.has(c.status) ? "var(--good)" : "var(--serious)" }} title={c.status_detail}>{c.status}</span></td>
                  {cols.map((col) => <td key={col.key}>{col.fmt(c[col.key])}</td>)}
                </tr>
                {isOpen && c.videos.map((v: any) => (
                  <tr key={c.campaign_id + v.ad_id} style={{ background: "var(--grid)" }}>
                    <td className="l" style={{ paddingLeft: 28 }}>{v.name}{v.creator && <div className="muted" style={{ fontSize: 12 }}>{v.creator}</div>}</td>
                    <td className="l"><span className="badge" style={{ color: STATUS_OK.has(v.status) ? "var(--good)" : "var(--serious)" }} title={v.status_detail}>{v.status}</span></td>
                    {vcols.map((col) => <td key={col.key}>{col.fmt(v[col.key])}</td>)}
                  </tr>
                ))}
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** Ghi mốc điều chỉnh GMV Max và so ROI từng video trước/sau mốc (số liệu theo ngày từ API). */
function ChangeCompare() {
  const list = useApi<any[]>("/ads/changes");
  const [sel, setSel] = useState<number | null>(null);
  const [day, setDay] = useState("");
  const [note, setNote] = useState("");
  const [err, setErr] = useState("");
  const cmp = useApi<any>(sel ? `/ads/changes/${sel}/compare` : null);
  const add = async () => {
    setErr("");
    try {
      await api("/ads/changes", { method: "POST", body: JSON.stringify({ day, note }) });
      setNote(""); list.refetch();
    } catch (e) { setErr(String(e)); }
  };
  const del = async () => {
    if (!sel || !window.confirm("Xoá mốc điều chỉnh này?")) return;
    await api(`/ads/changes/${sel}`, { method: "DELETE" });
    setSel(null); list.refetch();
  };
  const c = cmp.data;
  const roi = (v: number | null | undefined) => (v == null ? "–" : v.toFixed(2) + "x");
  const dRoi = (v: number | null | undefined) => (v == null ? "–" : `${v > 0 ? "+" : ""}${v.toFixed(2)}`);
  return (
    <Card title="So sánh trước/sau điều chỉnh · TikTok GMV Max"
      sub="ROI = tổng doanh thu / tổng chi trong kỳ. Trước: 7 ngày trước mốc. Sau: ngày mốc và 6 ngày sau. Cần tối thiểu 5 ngày sau mốc mới kết luận.">
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
        <input type="date" value={day} onChange={(e) => setDay(e.target.value)} aria-label="Ngày điều chỉnh" />
        <input type="text" value={note} maxLength={255} placeholder="Ghi chú, ví dụ: tắt 3 video ROI thấp" onChange={(e) => setNote(e.target.value)} style={{ flex: 1, minWidth: 220 }} aria-label="Ghi chú" />
        <button className="chip" disabled={!day || !note.trim()} onClick={add}>Ghi mốc</button>
        <select value={sel ?? ""} onChange={(e) => setSel(e.target.value ? Number(e.target.value) : null)} aria-label="Chọn mốc">
          <option value="">— chọn mốc —</option>
          {(list.data ?? []).map((m: any) => <option key={m.id} value={m.id}>{fmtD(m.day)} · {m.note}</option>)}
        </select>
        {sel && <button className="chip" onClick={del}>Xoá mốc</button>}
      </div>
      {err && <p className="error">Lỗi: {err}</p>}
      {sel && cmp.isLoading && <p className="muted">Đang tải…</p>}
      {c && (
        <>
          <p className="sub" style={{ marginTop: 0 }}>
            Trước: {fmtD(c.before_window[0])}–{fmtD(c.before_window[1])} · Sau: {fmtD(c.after_window[0])}–{fmtD(c.after_window[1])} ({c.after_days}/{c.min_after_days} ngày đã đủ)
          </p>
          {!c.ready && <Insight level="info" title="Chưa đủ ngày để kết luận" detail={`Cần ${c.min_after_days} ngày sau mốc. Hiện mới có ${c.after_days} ngày; thuật toán của TikTok còn học trong giai đoạn này.`} />}
          {c.videos.length === 0
            ? <p className="muted">Chưa có số liệu video theo ngày trong hai cửa sổ. Cần đồng bộ video GMV Max theo ngày (Cấu hình → TikTok Ads).</p>
            : <Table<any> rows={c.videos} cols={[
                { key: "name", label: "Video", left: true },
                { key: "status", label: "Kết luận", fmt: (v) => v },
                { key: "before_roi", label: "ROI trước", fmt: roi },
                { key: "after_roi", label: "ROI sau", fmt: roi },
                { key: "roi_change", label: "Thay đổi", fmt: dRoi },
                { key: "before_spend", label: "Chi trước", fmt: money },
                { key: "after_spend", label: "Chi sau", fmt: money },
                { key: "before_orders", label: "Đơn trước", fmt: cnt },
                { key: "after_orders", label: "Đơn sau", fmt: cnt },
              ]} />}
        </>
      )}
    </Card>
  );
}

export default function Ads() {
  const [ch, setCh] = useState("tiktok_gmvmax");
  const { range, setRange, q } = useRangeQuery<any>("/ads/channels", "30");
  const mon = useApi<any>("/ads/monitor");
  const bd = useApi<any>(`/ads/breakdown?${qs(range)}`);
  const d = q.data;
  const m = mon.data;
  const meta = CHANNELS.find((c) => c.key === ch)!;
  const isGm = ch === "tiktok_gmvmax";
  const per = d?.channels?.find((c: any) => c.channel === ch);
  const cm = m?.channels?.find((c: any) => c.channel === ch);
  const alerts = (m?.alerts ?? []).filter((a: any) => a.channel === ch || a.channel === "tiktok");
  const events = (m?.events ?? []).filter((e: any) => e.channel === ch || e.channel === "tiktok" || e.channel === "all");
  const w = m?.windows;
  const target = d?.min_roas ?? m?.min_roas;
  const ctrTarget = cm?.compare?.find((c: any) => c.metric === "ctr")?.target;
  const bdCh = bd.data?.channels?.find((c: any) => c.channel === meta.bd);

  return (
    <>
      <div className="toolbar">
        <h2 style={{ flex: 1 }}>Phân tích Ads</h2>
        <DateRange value={range} onChange={setRange} />
      </div>
      <p className="sub" style={{ marginTop: -6, marginBottom: 12 }}>
        Nguồn: chi ads TikTok lấy từ TikTok Marketing API (khi đã nhập token trong Cấu hình) hoặc dữ liệu đã nhập/import. Shopee và Lazada chưa kết nối API nên chưa có dữ liệu.
        {m && <> Theo dõi cập nhật cùng nhịp sync 10 phút · dữ liệu đến {m.data_through ? fmtD(m.data_through) : "–"} · kiểm tra lúc {dt(m.checked_at)}.</>}
      </p>
      <div className="chips" role="tablist" aria-label="Channel">
        {CHANNELS.map((c) => (
          <button key={c.key} role="tab" aria-selected={c.key === ch} className={c.key === ch ? "chip on" : "chip"}
            disabled={c.off} title={c.off ? "Chưa kết nối API ads" : undefined} onClick={() => setCh(c.key)}>
            {c.label} {c.off && <span className="muted">· chưa kết nối</span>}
          </button>
        ))}
      </div>
      <Loading q={q} />

      {meta.off && (
        <Card title={`${meta.label}: chưa có dữ liệu ads`} sub="Khi kết nối API ads của sàn, channel này sẽ có số liệu và cảnh báo riêng.">
          <p className="muted">Không có dữ liệu để hiển thị.</p>
        </Card>
      )}

      {!meta.off && d && (
        <>
          <div className="grid kpis">
            {isGm ? (
              <>
                <Kpi label="Chi GMV Max" value={vndK(per?.spend)} sub={`${per ? pct(per.share) : "–"} tổng chi TikTok · ${per?.days ?? 0} ngày có chi`} />
                <Kpi label="Doanh thu GMV Max" value={vndK(per?.revenue)} sub="Doanh thu do nền tảng gán cho GMV Max" />
                <Kpi label="ROAS GMV Max" value={x2(per?.roas)}
                  sub={`Target ${target}x · ${per?.roas == null ? "chưa có chi" : per.roas >= target ? "đạt" : "dưới target"}`} />
              </>
            ) : (
              <>
                <Kpi label="Chi BASIC" value={vndK(per?.spend)} sub={`${per ? pct(per.share) : "–"} tổng chi TikTok · ${per?.days ?? 0} ngày có chi`} />
                <Kpi label="Impressions" value={per?.impressions == null ? "–" : num(per.impressions)} sub={per?.cpm == null ? undefined : `CPM ${vnd(per.cpm)}`} />
                <Kpi label="CTR" value={per?.clicks ? pct(per.ctr, 2) : "–"}
                  sub={per?.clicks ? `Target ${ctrTarget == null ? "–" : (ctrTarget * 100).toFixed(1) + "%"} · ${num(per.clicks)} clicks` : "Dữ liệu chưa có clicks, không tính được CTR"} />
                <Kpi label="CPC" value={money(per?.cpc)} sub={per?.clicks == null ? undefined : `${num(per.clicks)} clicks`} />
              </>
            )}
          </div>

          <Card title={`Chi theo ngày · ${meta.label}`} sub="Chỉ số của channel này (chi thực tế)">
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={d.daily} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid vertical={false} />
                <XAxis dataKey="day" tickFormatter={ddmm} minTickGap={24} tickLine={false} />
                <YAxis tickFormatter={short} width={56} axisLine={false} tickLine={false} />
                <Tooltip content={<ChartTooltip fmt={vnd} labelFmt={ddmm} />} cursor={{ fill: "var(--grid)" }} />
                <Bar dataKey={isGm ? "gm_spend" : "basic_spend"} name={meta.label} fill={meta.color} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </Card>

          <Card title={`Campaign và video · ${meta.label}`}
            sub={isGm ? `Bấm ▸ để xem video trong campaign. Video: số liệu tích luỹ ${bdCh?.video_window?.start ? fmtD(bdCh.video_window.start) + "–" + fmtD(bdCh.video_window.end) : "(chưa đồng bộ)"} từ API. Trạng thái theo ROI so với target.`
                      : "Bấm ▸ để xem từng video (ad) trong campaign. Trạng thái theo CTR, chuyển đổi và ngưỡng impressions."}
            right={bdCh && <span className="muted">Tổng chi {vndK(bdCh.total_spend)}</span>}>
            {bd.error && <p className="error">Lỗi: {String(bd.error)}</p>}
            {bdCh && bdCh.campaigns.length > 0
              ? <PerfTable rows={bdCh.campaigns} isGm={isGm} />
              : <p className="muted">Chưa có dữ liệu campaign trong kỳ. Để có dữ liệu, nhập token TikTok Marketing API ở Cấu hình (mục TikTok Ads) rồi chạy đồng bộ.</p>}
          </Card>

          {isGm && <ChangeCompare />}

          <h3 style={{ margin: "24px 0 8px" }}>Phân tích & đề xuất · {meta.label}</h3>
          <div className="grid cols-2">
            <Card title="So sánh tuần & target" sub="7 ngày gần nhất so với 7 ngày trước; cột Target lấy từ ngưỡng ở Cấu hình">
              {cm ? (
                <Table<any> rows={cm.compare} cols={[
                  { key: "label", label: "Chỉ số", left: true },
                  { key: "current", label: "7 ngày gần nhất", fmt: (v, r) => FMT[r.metric](v) },
                  { key: "previous", label: "7 ngày trước", fmt: (v, r) => FMT[r.metric](v) },
                  { key: "change", label: "Thay đổi", fmt: (v) => chg(v) },
                  { key: "target", label: "Target", fmt: (v, r) => (v == null ? "–" : FMT[r.metric](v)) },
                  { key: "status", label: "Trạng thái", fmt: (v) => v ?? "–" },
                ]} />
              ) : <p className="muted">Chưa có dữ liệu.</p>}
            </Card>
            <Card title="Cảnh báo & đề xuất"
              sub={w ? `Hôm qua ${ddmm(m.yesterday)} so với trung bình 7 ngày trước. So sánh tuần: ${ddmm(w.current[0])}–${ddmm(w.current[1])} với ${ddmm(w.previous[0])}–${ddmm(w.previous[1])}.` : undefined}>
              <div className="scroll" style={{ maxHeight: 360 }}>
                {alerts.length === 0 && <Insight level="success" title="Không có giảm bất thường" detail="Các chỉ số 7 ngày gần nhất và hôm qua chưa vượt ngưỡng cảnh báo. Cách tính và ngưỡng: xem docs/business/kpi-formulas.md." />}
                {alerts.map((a: any) => <Insight key={a.key} level={a.level} title={a.title} detail={`${a.detail} Đề xuất: ${a.suggestion}`} />)}
              </div>
            </Card>
          </div>
          <Card title="Lịch sử cảnh báo & báo cáo" sub="Cảnh báo tối đa 1 lần/24h cho mỗi luật; báo cáo so sánh tuần lập mỗi 2 ngày">
            <div className="scroll" style={{ maxHeight: 320 }}>
              {events.length === 0 && <p className="muted">Chưa có cảnh báo hoặc báo cáo trong 14 ngày.</p>}
              {events.map((e: any) => (
                <Insight key={e.id} level={e.kind === "alert" ? e.level : "info"}
                  title={`${dt(e.created_at)} · ${KIND[e.kind] ?? e.kind}${e.kind === "alert" ? ` · ${LEVEL[e.level] ?? e.level}` : ""}`}
                  detail={e.title + (e.detail ? ` — ${e.detail}` : "")} />
              ))}
            </div>
          </Card>
        </>
      )}
    </>
  );
}
