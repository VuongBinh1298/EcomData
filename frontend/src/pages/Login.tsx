import { FormEvent, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";

export default function Login() {
  const { refresh } = useAuth();
  const [u, setU] = useState(""); const [p, setP] = useState("");
  const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr("");
    try { await api("/auth/login", { method: "POST", body: JSON.stringify({ username: u, password: p }) }); refresh(); }
    catch (x: any) { setErr(x.message); } finally { setBusy(false); }
  };
  return (
    <div className="login-wrap">
      <form className="card login" onSubmit={submit}>
        <h1>📊 Sales Analytics</h1>
        <p className="sub">Đăng nhập để xem báo cáo bán hàng</p>
        <label htmlFor="u">Tên đăng nhập</label>
        <input id="u" autoFocus autoComplete="username" value={u} onChange={(e) => setU(e.target.value)} required />
        <label htmlFor="p">Mật khẩu</label>
        <input id="p" type="password" autoComplete="current-password" value={p} onChange={(e) => setP(e.target.value)} required />
        {err && <p className="error" role="alert">{err}</p>}
        <button className="primary" disabled={busy}>{busy ? "Đang đăng nhập…" : "Đăng nhập"}</button>
      </form>
    </div>
  );
}
