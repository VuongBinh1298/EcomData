const nf = new Intl.NumberFormat("vi-VN");
export const vnd = (v: number | null | undefined) => (v == null ? "–" : `${nf.format(Math.round(v))}đ`);
export const num = (v: number | null | undefined) => (v == null ? "–" : nf.format(Math.round(v)));
export const short = (v: number) => {
  const a = Math.abs(v);
  if (a >= 1e9) return `${(v / 1e9).toFixed(1)}tỷ`;
  if (a >= 1e6) return `${(v / 1e6).toFixed(a >= 1e8 ? 0 : 1)}tr`;
  if (a >= 1e3) return `${(v / 1e3).toFixed(0)}k`;
  return `${v}`;
};
export const pct = (v: number | null | undefined, d = 1) => (v == null ? "–" : `${(v * 100).toFixed(d)}%`);
export const ddmm = (s: string) => { const [, m, d] = s.slice(0, 10).split("-"); return `${d}/${m}`; };

export const PLATFORMS = ["tiktok", "shopee", "lazada"] as const;
export const PF_LABEL: Record<string, string> = { tiktok: "TikTok Shop", shopee: "Shopee", lazada: "Lazada" };
// fixed slot per entity: color follows the platform, never its rank
export const PF_COLOR: Record<string, string> = { tiktok: "var(--s1)", shopee: "var(--s2)", lazada: "var(--s3)" };
// compact money for KPI tiles: 2,05 tỷđ · 873,6 trđ
export const vndK = (v: number | null | undefined) => {
  if (v == null) return "–";
  const a = Math.abs(v), f = (x: number, d: number) => x.toLocaleString("vi-VN", { maximumFractionDigits: d });
  if (a >= 1e9) return `${f(v / 1e9, 2)} tỷđ`;
  if (a >= 1e6) return `${f(v / 1e6, 1)} trđ`;
  return vnd(v);
};
