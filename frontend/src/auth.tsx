import { createContext, ReactNode, useContext, useEffect } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api";

export type User = { id: number; username: string; full_name: string; role: "admin" | "seller" };
type Ctx = { user: User | null; loading: boolean; refresh: () => void; logout: () => Promise<void> };
const AuthCtx = createContext<Ctx>({ user: null, loading: true, refresh: () => {}, logout: async () => {} });

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const me = useQuery<User | null>({
    queryKey: ["me"],
    queryFn: () => api<User>("/auth/me").catch(() => null),
    refetchInterval: false, staleTime: Infinity,
  });
  useEffect(() => {
    const off = () => { qc.setQueryData(["me"], null); };
    window.addEventListener("sa:unauthorized", off);
    return () => window.removeEventListener("sa:unauthorized", off);
  }, [qc]);
  const value: Ctx = {
    user: me.data ?? null,
    loading: me.isLoading,
    refresh: () => qc.invalidateQueries({ queryKey: ["me"] }),
    logout: async () => { await api("/auth/logout", { method: "POST" }).catch(() => {}); qc.clear(); qc.setQueryData(["me"], null); },
  };
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}

export const useAuth = () => useContext(AuthCtx);
