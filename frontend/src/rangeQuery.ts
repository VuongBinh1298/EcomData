import { useApi } from "./api";
import { Rng, qs, useRange } from "./components/DateRange";

/** One independent date range + query per chart/table. */
export function useRangeQuery<T = any>(path: string, preset = "30", extra = "") {
  const [range, setRange] = useRange(preset);
  const q = useApi<T>(`${path}?${qs(range)}${extra}`);
  return { range, setRange: setRange as (r: Rng) => void, q };
}
