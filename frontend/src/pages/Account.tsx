import { FormEvent, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Card } from "../components/ui";

export default function Account() {
  const { user } = useAuth();
  const [f, setF] = useState({ current_password: "", new_password: "", confirm: "" });
  const [msg, setMsg] = useState(""); const [err, setErr] = useState("");
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setMsg(""); setErr("");
    if (f.new_password !== f.confirm) return setErr("Mật khẩu nhập lại không khớp");
    try {
      await api("/auth/change-password", { method: "POST", body: JSON.stringify({ current_password: f.current_password, new_password: f.new_password }) });
      setMsg("Đã đổi mật khẩu. Các phiên đăng nhập khác đã bị đăng xuất."); setF({ current_password: "", new_password: "", confirm: "" });
    } catch (x: any) { setErr(x.message); }
  };
  return (
    <>
      <div className="toolbar"><h2>Tài khoản</h2></div>
      <Card title={`${user?.full_name || user?.username} (${user?.role})`} sub={`Tên đăng nhập: ${user?.username}`}>
        <form className="form" onSubmit={submit} style={{ maxWidth: 360 }}>
          <label>Mật khẩu hiện tại</label>
          <input type="password" autoComplete="current-password" value={f.current_password} onChange={(e) => setF({ ...f, current_password: e.target.value })} required />
          <label>Mật khẩu mới (≥ 8 ký tự, có chữ và số)</label>
          <input type="password" autoComplete="new-password" value={f.new_password} onChange={(e) => setF({ ...f, new_password: e.target.value })} required />
          <label>Nhập lại mật khẩu mới</label>
          <input type="password" autoComplete="new-password" value={f.confirm} onChange={(e) => setF({ ...f, confirm: e.target.value })} required />
          <div style={{ marginTop: 14 }}><button className="primary">Đổi mật khẩu</button></div>
          {msg && <p className="ok-msg">{msg}</p>}{err && <p className="error">{err}</p>}
        </form>
      </Card>
    </>
  );
}
