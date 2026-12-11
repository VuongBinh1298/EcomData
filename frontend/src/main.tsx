import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, MemoryRouter, useLocation } from "react-router-dom";
import { ReactNode, useEffect } from "react";
import { STATIC } from "./static";
import App from "./App";
import { AuthProvider } from "./auth";
import "./styles.css";

const qc = new QueryClient({
  defaultOptions: { queries: { staleTime: 30_000, retry: (n, e: any) => e?.status !== 401 && e?.status !== 403 && n < 1 } },
});

// Static snapshot: route in memory, mirror the page in a plain #name (the only hash the host passes through).
function HashSync() {
  const { pathname } = useLocation();
  useEffect(() => { history.replaceState(null, "", pathname === "/" ? location.pathname : `#${pathname.slice(1)}`); }, [pathname]);
  return null;
}
const Router = ({ children }: { children: ReactNode }) => STATIC
  ? <MemoryRouter initialEntries={[`/${location.hash.slice(1)}`]}><HashSync />{children}</MemoryRouter>
  : <BrowserRouter>{children}</BrowserRouter>;

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={qc}>
      <AuthProvider>
        <Router><App /></Router>
      </AuthProvider>
    </QueryClientProvider>
  </StrictMode>,
);
