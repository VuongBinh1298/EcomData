import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { useApi } from "./api";
import { useAuth } from "./auth";
import { SNAP_DATE, STATIC } from "./static";
import Login from "./pages/Login";
import Overview from "./pages/Overview";
import Health from "./pages/Health";
import Strategy from "./pages/Strategy";
import Products from "./pages/Products";
import Cashflow from "./pages/Cashflow";
import Wallet from "./pages/Wallet";
import Money from "./pages/Money";
import Pnl from "./pages/Pnl";
import Ads from "./pages/Ads";
import Customers from "./pages/Customers";
import Inputs from "./pages/Inputs";
import Account from "./pages/Account";
import AdminSettings from "./pages/admin/Settings";
import AdminUsers from "./pages/admin/Users";

const MAIN = [
  ["/", "Tổng quan"], ["/health", "Health vs kế hoạch"], ["/strategy", "Đề xuất chiến lược"], ["/products", "Hiệu suất sản phẩm"],
  ["/cashflow", "Dòng tiền"], ["/wallet", "Ví sàn"], ["/money", "Dòng tiền tổng"], ["/pnl", "Lời / Lỗ"], ["/ads", "Phân tích Ads"], ["/customers", "Khách hàng (RFM)"], ["/inputs", "Giá vốn & Ads"],
];
const ADMIN = [["/admin/settings", "Cấu hình & API key"], ["/admin/users", "Quản lý user"]];

type Conn = { platform: string; state: "connected" | "pending" | "failed" | "lost" | "off" | "mock"; message: string };
const CONN_ICON: Record<string, string> = { connected: "✓", pending: "…", failed: "✕", lost: "✕", off: "–", mock: "▲" };

export default function App() {
  const { user, loading, logout } = useAuth();
  const st = useApi<any>(user ? "/status" : null);
  if (loading) return <div className="login-wrap muted">Đang tải…</div>;
  if (!user) return <Login />;
  const isAdmin = user.role === "admin";
  const badConns: Conn[] = (st.data?.connections ?? []).filter((c: Conn) => c.state === "failed" || c.state === "lost");
  return (
    <div className="layout">
      <nav>
        <h1>📊 Sales Analytics</h1>
        {MAIN.map(([to, label]) => <NavLink key={to} to={to} end={to === "/"}>{label}</NavLink>)}
        {isAdmin && <><div className="sep">Quản trị</div>{ADMIN.map(([to, label]) => <NavLink key={to} to={to}>{label}</NavLink>)}</>}
        <div className="sync">
          {STATIC ? <>Ảnh chụp dữ liệu<br />{SNAP_DATE.split("-").reverse().join("/")}</> : st.data && <>Sync mỗi {st.data.interval_min} phút<br />Lần tới: {st.data.next_sync ? new Date(st.data.next_sync).toLocaleTimeString("vi-VN") : "–"}<br />
            Nguồn: {Object.entries(st.data.sources).map(([k, v]) => `${k}:${v}`).join(", ")}</>}
          {!STATIC && st.data?.connections?.map((c: Conn) => (
            <div key={c.platform} className={`conn conn-${c.state}`} role="status">
              <b aria-hidden>{CONN_ICON[c.state] ?? "–"}</b> {c.message}
            </div>
          ))}
        </div>
        <div className="me">
          <b>{user.full_name || user.username}</b>{user.username}<span className="role">{user.role}</span>
          {!STATIC && <div className="me-links">
            <NavLink to="/account">Tài khoản</NavLink>
            <button type="button" onClick={() => logout()}>Đăng xuất</button>
          </div>}
        </div>
      </nav>
      <main>
        {!STATIC && badConns.length > 0 && <div className="notice notice-bad" role="alert">
          ⚠ Kết nối API có vấn đề: {badConns.map((c: Conn) => c.message).join(" · ")}
        </div>}
        {STATIC && <div className="notice">Bản xem tĩnh, chỉ đọc, chụp ngày {SNAP_DATE.split("-").reverse().join("/")}. Đơn hàng là dữ liệu mock/sandbox; chi phí ads TikTok là số thật.
          Dùng được các khoảng chọn nhanh; nhập liệu, đồng bộ và quản trị chỉ có trên app tại sale-analyze.local.</div>}
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/health" element={<Health />} />
          <Route path="/strategy" element={<Strategy />} />
          <Route path="/products" element={<Products />} />
          <Route path="/cashflow" element={<Cashflow />} />
          <Route path="/wallet" element={<Wallet />} />
          <Route path="/money" element={<Money />} />
          <Route path="/pnl" element={<Pnl />} />
          <Route path="/ads" element={<Ads />} />
          <Route path="/customers" element={<Customers />} />
          <Route path="/inputs" element={<Inputs />} />
          <Route path="/account" element={<Account />} />
          <Route path="/admin/settings" element={isAdmin ? <AdminSettings /> : <Navigate to="/" />} />
          <Route path="/admin/users" element={isAdmin ? <AdminUsers /> : <Navigate to="/" />} />
          <Route path="/settings" element={<Navigate to={isAdmin ? "/admin/settings" : "/"} />} />
          <Route path="*" element={<Navigate to="/" />} />
        </Routes>
      </main>
    </div>
  );
}
