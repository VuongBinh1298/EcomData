export type St = "good" | "warn" | "bad" | "na";
const MAP: Record<St, { icon: string; label: string; cls: string }> = {
  good: { icon: "✓", label: "Tốt", cls: "st-good" },
  warn: { icon: "▲", label: "Cảnh báo", cls: "st-warn" },
  bad: { icon: "✕", label: "Xấu", cls: "st-bad" },
  na: { icon: "–", label: "Chưa có", cls: "st-na" },
};
export function StatusBadge({ s, text }: { s: St; text?: string }) {
  const m = MAP[s] ?? MAP.na;
  return <span className={`status ${m.cls}`}><b aria-hidden>{m.icon}</b>{text ?? m.label}</span>;
}
export const statusCls = (s: St) => (MAP[s] ?? MAP.na).cls;
