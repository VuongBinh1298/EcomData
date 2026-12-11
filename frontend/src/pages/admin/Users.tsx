import { FormEvent, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, useApi } from "../../api";
import { Card, Loading, Table } from "../../components/ui";

const dt = (v: string | null) => (v ? new Date(v).toLocaleString("vi-VN") : "–");

export default function Users() {
  const qc = useQueryClient();
  const users = useApi<any[]>("/admin/users", { refetch: false });
  const [f, setF] = useState({ username: "", full_name: "", password: "" });
  const [err, setErr] = useState(""); const [msg, setMsg] = useState("");
  const done = (m: string) => { setErr(""); setMsg(m); qc.invalidateQueries({ queryKey: ["/admin/users"] }); };
  const fail = (e: any) => { setMsg(""); setErr(e.message); };
  const create = useMutation({
    mutationFn: () => api("/admin/users", { method: "POST", body: JSON.stringify(f) }),
    onSuccess: () => { done(`Đã tạo seller "${f.username}"`); setF({ username: "", full_name: "", password: "" }); }, onError: fail,
  });
  const patch = useMutation({
    mutationFn: ({ id, body }: { id: number; body: any }) => api(`/admin/users/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
    onSuccess: () => done("Đã cập nhật"), onError: fail,
  });
  const del = useMutation({ mutationFn: (id: number) => api(`/admin/users/${id}`, { method: "DELETE" }), onSuccess: () => done("Đã xoá"), onError: fail });
  const submit = (e: FormEvent) => { e.preventDefault(); create.mutate(); };

  return (
    <>
      <div className="toolbar"><h2>Quản lý user</h2></div>
      <Card title="Tạo tài khoản seller" sub="Chỉ tạo được role seller. Không thể tạo thêm admin từ giao diện hay API.">
        <form className="form form-grid" onSubmit={submit}>
          <div><label>Tên đăng nhập</label><input value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} placeholder="vd: lan.nguyen" required /></div>
          <div><label>Họ tên</label><input value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></div>
          <div><label>Mật khẩu ban đầu (≥ 8 ký tự, có chữ và số)</label><input type="password" autoComplete="new-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} required /></div>
          <div><label>Role</label><input value="seller" disabled /></div>
          <div style={{ alignSelf: "end" }}><button className="primary" disabled={create.isPending}>Tạo seller</button></div>
        </form>
        {msg && <p className="ok-msg">{msg}</p>}{err && <p className="error">{err}</p>}
      </Card>
      <Card title="Danh sách user">
        <Loading q={users} />
        {users.data && <Table rows={users.data} cols={[
          { key: "username", label: "Tên đăng nhập", left: true },
          { key: "full_name", label: "Họ tên", left: true },
          { key: "role", label: "Role", left: true, fmt: (v) => <span className="role">{v}</span> },
          { key: "active", label: "Trạng thái", left: true, fmt: (v) => <span className={`status ${v ? "st-good" : "st-na"}`}>{v ? "Hoạt động" : "Đã khoá"}</span> },
          { key: "last_login", label: "Đăng nhập gần nhất", left: true, fmt: dt },
          { key: "id", label: "", fmt: (_v, r) => r.role === "admin" ? <span className="muted">—</span> : (
            <div className="row-actions">
              <button onClick={() => patch.mutate({ id: r.id, body: { active: !r.active } })}>{r.active ? "Khoá" : "Mở khoá"}</button>
              <button onClick={() => { const p = prompt(`Mật khẩu mới cho ${r.username}:`); if (p) patch.mutate({ id: r.id, body: { password: p } }); }}>Đặt lại MK</button>
              <button className="danger" onClick={() => confirm(`Xoá user ${r.username}?`) && del.mutate(r.id)}>Xoá</button>
            </div>) },
        ]} />}
      </Card>
    </>
  );
}
