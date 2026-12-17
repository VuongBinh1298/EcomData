import { useState } from "react";
import { today } from "../static";

export type Rng = { start: string; end: string };
const iso = (d: Date) => d.toLocaleDateString("sv-SE"); // YYYY-MM-DD in local time
const addDays = (d: Date, n: number) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };

export const lastN = (n: number): Rng => { const e = today(); return { start: iso(addDays(e, -(n - 1))), end: iso(e) }; };
export const qs = (r: Rng) => `start=${r.start}&end=${r.end}`;
export const fmtD = (s: string) => s.slice(0, 10).split("-").reverse().join("/");

const PRESETS: Record<string, () => Rng> = {
  today: () => { const n = iso(today()); return { start: n, end: n }; },
  yesterday: () => { const y = iso(addDays(today(), -1)); return { start: y, end: y }; },
  "7": () => lastN(7),
  "30": () => lastN(30),
  "90": () => lastN(90),
  "180": () => lastN(180),
  month: () => { const n = today(); return { start: iso(new Date(n.getFullYear(), n.getMonth(), 1)), end: iso(n) }; },
  prevMonth: () => { const n = today(); return { start: iso(new Date(n.getFullYear(), n.getMonth() - 1, 1)), end: iso(new Date(n.getFullYear(), n.getMonth(), 0)) }; },
  year: () => { const n = today(); return { start: iso(new Date(n.getFullYear(), 0, 1)), end: iso(n) }; },
};
// Thứ tự menu chọn nhanh: Hôm nay, Hôm qua, 7 ngày qua, 30 ngày qua, 3 tháng qua (90 ngày), Tuỳ chọn tháng.
const MENU = ["today", "yesterday", "7", "30", "90", "pick"];
const LABEL: Record<string, string> = {
  today: "Hôm nay", yesterday: "Hôm qua",
  "7": "7 ngày qua", "30": "30 ngày qua", "90": "3 tháng qua", "180": "180 ngày", month: "Tháng này", prevMonth: "Tháng trước",
  year: "Từ đầu năm", pick: "Tuỳ chọn tháng", custom: "Tuỳ chọn",
};

/** Khoảng của cả một tháng (YYYY-MM). Tháng tương lai vẫn hợp lệ, chỉ không có dữ liệu. */
export const monthRange = (ym: string): Rng => {
  const [y, m] = ym.split("-").map(Number);
  return { start: iso(new Date(y, m - 1, 1)), end: iso(new Date(y, m, 0)) };
};

export function useRange(preset = "30") { return useState<Rng>(PRESETS[preset]()); }

export default function DateRange({ value, onChange, compact = false, maxEnd }: {
  value: Rng; onChange: (r: Rng) => void; compact?: boolean; maxEnd?: string;
}) {
  const [pick, setPick] = useState(false);
  const match = Object.keys(PRESETS).find((k) => { const p = PRESETS[k](); return p.start === value.start && p.end === value.end; }) ?? "custom";
  const set = (r: Rng) => { if (r.start && r.end && r.start <= r.end) onChange(r); };
  const pickValue = pick ? "pick" : match;
  return (
    <div className={`daterange${compact ? " compact" : ""}`} role="group" aria-label="Khoảng thời gian">
      <select value={pickValue} onChange={(e) => {
        const k = e.target.value;
        if (k === "pick") { setPick(true); onChange(monthRange(value.start.slice(0, 7))); return; }
        setPick(false);
        if (k !== "custom") onChange(PRESETS[k]());
      }} aria-label="Chọn nhanh">
        {MENU.map((k) => <option key={k} value={k}>{LABEL[k]}</option>)}
        {pickValue === "custom" && <option value="custom" disabled>{LABEL.custom}</option>}
      </select>
      {pick && <input type="month" value={value.start.slice(0, 7)} aria-label="Chọn tháng" onChange={(e) => e.target.value && onChange(monthRange(e.target.value))} />}
      <input type="date" value={value.start} max={value.end} aria-label="Từ ngày" onChange={(e) => set({ ...value, start: e.target.value })} />
      <span className="muted">→</span>
      <input type="date" value={value.end} min={value.start} max={maxEnd} aria-label="Đến ngày" onChange={(e) => set({ ...value, end: e.target.value })} />
    </div>
  );
}
