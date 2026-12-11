import { useMemo, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, useApi } from "../../api";
import { Card, Loading, Table } from "../../components/ui";
import { PF_LABEL, num } from "../../format";

type F = { key: string; label: string; group: string; type: string; choices: string[]; help: string; value: any; has_value: boolean };

function SettingsForm({ fields }: { fields: F[] }) {
  const qc = useQueryClient();
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState(""); const [err, setErr] = useState("");
  const groups = useMemo(() => [...new Set(fields.map((f) => f.group))], [fields]);
  const save = useMutation({
    mutationFn: () => api("/admin/settings", { method: "PUT", body: JSON.stringify(edits) }),
    onSuccess: (r: any) => { setEdits({}); setErr(""); setMsg(`Đã lưu ${r.changed.length} mục, áp dụng ngay.`); qc.invalidateQueries(); },
    onError: (e: any) => { setMsg(""); setErr(e.message); },
  });
  const dirty = Object.keys(edits).length > 0;
  return (
    <>
      {groups.map((g) => (
        <Card key={g} title={g} sub={g.includes("TikTok") || g === "Shopee" || g === "Lazada"
          ? "Key bí mật được mã hoá trong DB và chỉ hiện 4 ký tự cuối. Để trống = giữ nguyên." : undefined}>
          <div className="form form-grid">
            {fields.filter((f) => f.group === g).map((f) => (
              <div key={f.key}>
                <label htmlFor={f.key}>{f.label}</label>
                {f.type === "choice" ? (
                  <select id={f.key} value={edits[f.key] ?? f.value} onChange={(e) => setEdits({ ...edits, [f.key]: e.target.value })}>
                    {f.choices.map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                ) : (
                  <input id={f.key} type={f.type === "secret" ? "password" : "text"} autoComplete="off"
                    inputMode={f.type === "int" || f.type === "float" ? "decimal" : undefined}
                    placeholder={f.type === "secret" ? (f.has_value ? `${f.value} (đã lưu)` : "chưa có") : ""}
                    value={edits[f.key] ?? (f.type === "secret" ? "" : String(f.value ?? ""))}
                    onChange={(e) => setEdits({ ...edits, [f.key]: e.target.value })} />
                )}
                {f.help && <div className="help">{f.help}</div>}
              </div>
            ))}
          </div>
        </Card>
      ))}
      <div className="toolbar" style={{ position: "sticky", bottom: 0, background: "var(--page)", padding: "10px 0" }}>
        <button className="primary" disabled={!dirty || save.isPending} onClick={() => save.mutate()}>Lưu cấu hình</button>
        {dirty && <button onClick={() => setEdits({})}>Huỷ thay đổi</button>}
        {msg && <span className="ok-msg">{msg}</span>}{err && <span className="error">{err}</span>}
      </div>
    </>
  );
}

export default function AdminSettings() {
  const qc = useQueryClient();
  const s = useApi<F[]>("/admin/settings", { refetch: false });
  const logs = useApi<any[]>("/admin/sync/logs");
  const tt = useApi<any>("/admin/oauth/tiktok/status");
  const months = useApi<string[]>("/health-check/months", { refetch: false });
  const [code, setCode] = useState("");
  const [planMsg, setPlanMsg] = useState("");
  const refresh = () => qc.invalidateQueries();
  const connect = useMutation({
    mutationFn: () => api("/admin/oauth/tiktok/exchange", { method: "POST", body: JSON.stringify({ code }) }),
    onSuccess: () => { setCode(""); refresh(); },
  });
  const sync = useMutation({ mutationFn: () => api("/admin/sync/run", { method: "POST" }), onSuccess: refresh });
  const uploadPlan = useMutation({
    mutationFn: (file: File) => { const fd = new FormData(); fd.append("file", file); return api("/admin/targets/upload", { method: "POST", body: fd }); },
    onSuccess: (r: any) => { setPlanMsg(`Đã lưu kế hoạch ${r.month}: ${r.weeks} tuần, ${r.skus} SKU`); refresh(); },
    onError: (e: any) => setPlanMsg(`Lỗi: ${e.message}`),
  });
  const download = async (m: string) => {
    const plan = await api(`/admin/targets/${m}`);
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(plan, null, 1)], { type: "application/json" }));
    a.download = `plan_${m}.json`; a.click();
  };

  return (
    <>
      <div className="toolbar">
        <h2 style={{ flex: 1 }}>Cấu hình & API key</h2>
        <button className="primary" disabled={sync.isPending} onClick={() => sync.mutate()}>{sync.isPending ? "Đang sync…" : "Sync ngay"}</button>
      </div>
      <div className="notice">Chỉ admin thấy trang này. Sau khi có key production: nhập App Key/Secret, đổi “Nguồn dữ liệu” sang <b>live</b>, xoá API base URL sandbox, rồi kết nối OAuth bên dưới.</div>
      <Card title="Kết nối TikTok Shop (OAuth)" sub="Sau khi seller cấp quyền, TikTok chuyển tới Redirect URL kèm ?code=… — dán mã hoặc nguyên URL vào đây (mã hết hạn nhanh)">
        {tt.data?.connected
          ? <p>✓ Đã kết nối shop <b>{tt.data.shop_name}</b> (ID {tt.data.shop_id}) · token hết hạn {new Date(tt.data.expires_at).toLocaleString("vi-VN")}</p>
          : <p className="muted">Chưa kết nối.</p>}
        <div style={{ display: "flex", gap: 8 }}>
          <input style={{ flex: 1 }} placeholder="Dán code hoặc URL dạng https://…?code=…" value={code} onChange={(e) => setCode(e.target.value)} />
          <button className="primary" disabled={!code || connect.isPending} onClick={() => connect.mutate()}>{connect.isPending ? "Đang kết nối…" : "Kết nối"}</button>
        </div>
        {connect.error && <p className="error">{String((connect.error as any).message)}</p>}
      </Card>
      <Loading q={s} />
      {s.data && <SettingsForm fields={s.data} />}
      <Card title="Kế hoạch mục tiêu (base cho Health)" sub="Mỗi tháng 1 file JSON: target_gmv, target_aov, weeks[], channels{}, skus[]. Tải file mẫu, sửa rồi upload lại.">
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          {months.data?.map((m) => <button key={m} onClick={() => download(m)}>⬇ plan_{m}.json</button>)}
          <label className="primary-like" style={{ cursor: "pointer" }}><span className="badge">⬆ Upload kế hoạch (.json)</span>
            <input type="file" accept=".json,application/json" hidden onChange={(e) => e.target.files?.[0] && uploadPlan.mutate(e.target.files[0])} /></label>
          {planMsg && <span className={planMsg.startsWith("Lỗi") ? "error" : "ok-msg"}>{planMsg}</span>}
        </div>
      </Card>
      <Card title="Lịch sử đồng bộ">
        <Loading q={logs} />
        {logs.data && <Table rows={logs.data} cols={[
          { key: "started_at", label: "Bắt đầu", left: true, fmt: (v) => new Date(v).toLocaleString("vi-VN") },
          { key: "platform", label: "Sàn", left: true, fmt: (v) => PF_LABEL[v] },
          { key: "source", label: "Nguồn", left: true },
          { key: "status", label: "Trạng thái", left: true, fmt: (v, r) => <span className={v === "error" ? "neg" : ""} title={r.error ?? ""}>{v === "ok" ? "✓ ok" : v === "error" ? "✕ lỗi" : v}</span> },
          { key: "orders_upserted", label: "Đơn", fmt: num },
          { key: "settlements_upserted", label: "Đối soát", fmt: num },
          { key: "finished_at", label: "Thời gian (s)", fmt: (v, r) => v ? ((+new Date(v) - +new Date(r.started_at)) / 1000).toFixed(1) : "–" },
        ]} />}
      </Card>
    </>
  );
}
