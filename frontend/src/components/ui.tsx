import { ReactNode, useMemo, useState } from "react";
import { PF_COLOR, PF_LABEL, PLATFORMS, pct } from "../format";
import { useApi } from "../api";

export function Card({ title, sub, children, right }: { title?: string; sub?: string; children: ReactNode; right?: ReactNode }) {
  return (
    <div className="card">
      {(title || right) && (
        <div style={{ display: "flex", alignItems: "baseline", gap: 12 }}>
          <div style={{ flex: 1 }}>{title && <h3>{title}</h3>}{sub && <p className="sub">{sub}</p>}</div>
          {right}
        </div>
      )}
      {children}
    </div>
  );
}

export function Delta({ v, invert = false }: { v: number | null | undefined; invert?: boolean }) {
  if (v == null) return <span className="delta flat">– so với kỳ trước</span>;
  const good = invert ? v < 0 : v > 0;
  const cls = Math.abs(v) < 0.005 ? "flat" : good ? "up" : "down";
  return <span className={`delta ${cls}`}>{v > 0 ? "▲" : v < 0 ? "▼" : "•"} {pct(Math.abs(v))} so với kỳ trước</span>;
}

export function Kpi({ label, value, delta, invert, title, sub, status }: {
  label: string; value: string; delta?: number | null; invert?: boolean; title?: string; sub?: ReactNode; status?: string;
}) {
  return (
    <div className={`card kpi ${status ?? ""}`} style={{ marginBottom: 0 }}>
      <div className="label">{label}</div>
      <div className="value" title={title}>{value}</div>
      {delta !== undefined && <Delta v={delta} invert={invert} />}
      {sub && <div className="sub">{sub}</div>}
    </div>
  );
}

export function PlatformLegend({ keys }: { keys: string[] }) {
  return (
    <div className="legend">
      {keys.map((k) => <span key={k}><i style={{ background: PF_COLOR[k] }} />{PF_LABEL[k] ?? k}</span>)}
    </div>
  );
}

const STATUS: Record<string, { color: string; icon: string; label: string }> = {
  danger: { color: "var(--critical)", icon: "!", label: "Nghiêm trọng" },
  warning: { color: "var(--serious)", icon: "▲", label: "Cảnh báo" },
  success: { color: "var(--good)", icon: "✓", label: "Tích cực" },
  info: { color: "var(--s1)", icon: "i", label: "Thông tin" },
};
export function Insight({ level, title, detail }: { level: string; title: string; detail: string }) {
  const s = STATUS[level] ?? STATUS.info;
  return (
    <div className="insight">
      <div className="icon" style={{ background: s.color }} title={s.label} aria-label={s.label}>{s.icon}</div>
      <div><div className="title">{title}</div><div className="detail">{detail}</div></div>
    </div>
  );
}

export type Col<T> = { key: keyof T & string; label: string; fmt?: (v: any, row: T) => ReactNode; left?: boolean };
export function Table<T extends Record<string, any>>({ rows, cols, initialSort }: { rows: T[]; cols: Col<T>[]; initialSort?: string }) {
  const [sort, setSort] = useState<{ k: string; d: number }>({ k: initialSort ?? "", d: -1 });
  const sorted = useMemo(() => {
    if (!sort.k) return rows;
    return [...rows].sort((a, b) => {
      const x = a[sort.k], y = b[sort.k];
      if (x == null) return 1; if (y == null) return -1;
      return (x > y ? 1 : x < y ? -1 : 0) * sort.d;
    });
  }, [rows, sort]);
  return (
    <div className="scroll">
      <table>
        <thead><tr>{cols.map((c) => (
          <th key={c.key} className={c.left ? "l" : ""} onClick={() => setSort({ k: c.key, d: sort.k === c.key ? -sort.d : -1 })}>
            {c.label}{sort.k === c.key ? (sort.d < 0 ? " ↓" : " ↑") : ""}
          </th>))}</tr></thead>
        <tbody>{sorted.map((r, i) => (
          <tr key={i}>{cols.map((c) => <td key={c.key} className={c.left ? "l" : ""}>{c.fmt ? c.fmt(r[c.key], r) : r[c.key]}</td>)}</tr>
        ))}</tbody>
      </table>
    </div>
  );
}

export function Loading({ q }: { q: { isLoading: boolean; error: unknown } }) {
  if (q.isLoading) return <p className="muted">Đang tải…</p>;
  if (q.error) return <p className="error">Lỗi: {String(q.error)}</p>;
  return null;
}

export function ChartTooltip({ active, payload, label, fmt, labelFmt }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="tooltip">
      <div style={{ marginBottom: 4, fontWeight: 600 }}>{labelFmt ? labelFmt(label) : label}</div>
      {payload.filter((p: any) => p.value != null).map((p: any) => (
        <div className="row" key={p.dataKey}>
          <span><i style={{ display: "inline-block", width: 8, height: 8, borderRadius: 2, background: p.color ?? p.stroke, marginRight: 6 }} />{PF_LABEL[p.dataKey] ?? p.name}</span>
          <span>{fmt ? fmt(p.value) : p.value}</span>
        </div>
      ))}
    </div>
  );
}

export function Hero({ label, value, title, status, statusText, sub, delta, invert }: {
  label: string; value: string; title?: string; status?: "good" | "warn" | "bad" | "na"; statusText?: string;
  sub?: ReactNode; delta?: number | null; invert?: boolean;
}) {
  const icon = { good: "✓", warn: "▲", bad: "✕", na: "–" }[status ?? "na"];
  const txt = statusText ?? { good: "Tốt", warn: "Cảnh báo", bad: "Xấu", na: "Chưa đủ dữ liệu" }[status ?? "na"];
  return (
    <div className={`card st-${status ?? "na"}`}>
      <div className="label">{label}</div>
      <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
        <div className="value" title={title}>{value}</div>
        <span className={`status st-${status ?? "na"}`}><b aria-hidden>{icon}</b>{txt}</span>
      </div>
      {delta !== undefined && <Delta v={delta} invert={invert} />}
      {sub && <div className="sub">{sub}</div>}
    </div>
  );
}

/** Tab con theo sàn: "all" = Tổng + các sàn đã kết nối (live). */
export function PlatformTabs({ value, onChange, platforms }: { value: string; onChange: (v: string) => void; platforms: readonly string[] }) {
  const tabs = ["all", ...platforms];
  return (
    <div className="chips" role="tablist" aria-label="Sàn" style={{ margin: "0 0 12px" }}>
      {tabs.map((p) => (
        <button key={p} type="button" role="tab" aria-selected={p === value} className={p === value ? "chip on" : "chip"} onClick={() => onChange(p)}>
          {p === "all" ? "Tổng" : PF_LABEL[p] ?? p}
        </button>
      ))}
    </div>
  );
}

/** Sàn đã kết nối API (nguồn live) theo /status. */
export function useLivePlatforms(): string[] {
  const st = useApi<any>("/status");
  return PLATFORMS.filter((p) => st.data?.sources?.[p] === "live");
}
