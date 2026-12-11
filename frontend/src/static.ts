/** Static (read-only snapshot) build: VITE_STATIC=1, data served from ./snap/*.json. */
export const STATIC = import.meta.env.VITE_STATIC === "1";
export const SNAP_DATE: string = import.meta.env.VITE_SNAP_DATE ?? "";
export const snapKey = (p: string) => p.replace(/^\//, "").replace(/[^A-Za-z0-9-]+/g, "_");
export const today = () => (STATIC && SNAP_DATE ? new Date(`${SNAP_DATE}T12:00:00`) : new Date());
