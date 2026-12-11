import { useQuery } from "@tanstack/react-query";
import { SNAP_DATE, STATIC, snapKey } from "./static";

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function snap<T>(path: string, init?: RequestInit): Promise<T> {
  if (init?.method && init.method !== "GET") throw new ApiError(405, "Bản xem tĩnh chỉ đọc — thao tác này chỉ làm được trên app tại sale-analyze.local");
  if (path === "/auth/me") return { id: 0, username: "snapshot", full_name: "Bản xem tĩnh", role: "seller" } as T;
  const r = await fetch(`./snap/${snapKey(path)}.json`);
  if (!r.ok) throw new ApiError(404, `Bản xem tĩnh chỉ có các khoảng chọn nhanh tính đến ${SNAP_DATE.split("-").reverse().join("/")}`);
  return r.json();
}

export async function api<T = any>(path: string, init?: RequestInit): Promise<T> {
  if (STATIC) return snap<T>(path, init);
  const isForm = init?.body instanceof FormData;
  const r = await fetch(`/api${path}`, {
    credentials: "same-origin",
    ...init,
    headers: isForm ? init?.headers : { "content-type": "application/json", ...(init?.headers ?? {}) },
  });
  if (r.status === 401 && !path.startsWith("/auth/")) window.dispatchEvent(new Event("sa:unauthorized"));
  if (!r.ok) {
    let msg = `${r.status}`;
    try { const j = await r.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail ?? j); } catch { /* not json */ }
    throw new ApiError(r.status, msg);
  }
  return r.json();
}

export const useApi = <T = any,>(path: string | null, opts: { refetch?: boolean } = {}) =>
  useQuery<T>({
    queryKey: [path],
    queryFn: () => api<T>(path!),
    enabled: !!path,
    refetchInterval: STATIC || opts.refetch === false ? false : 60_000,
  });
