import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, useApi } from "../api";
import { Card, Loading, Table } from "../components/ui";
import { PF_LABEL, PLATFORMS, num, vnd } from "../format";

export default function Inputs() {
  const qc = useQueryClient();
  const costs = useApi<any[]>("/costs");
  const ads = useApi<any[]>("/ads");
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [ad, setAd] = useState({ day: new Date().toISOString().slice(0, 10), platform: "tiktok", amount: "" });
  const refresh = () => qc.invalidateQueries();

  const saveCosts = useMutation({
    mutationFn: () => api("/costs", { method: "PUT", body: JSON.stringify(
      Object.entries(edits).filter(([, v]) => v !== "").map(([sku, v]) => ({
        sku, name: costs.data?.find((c) => c.sku === sku)?.name ?? "", cost_price: Number(v) }))) }),
    onSuccess: () => { setEdits({}); refresh(); },
  });
  const upload = useMutation({
    mutationFn: (f: File) => { const fd = new FormData(); fd.append("file", f); return api("/costs/upload", { method: "POST", body: fd }); },
    onSuccess: refresh,
  });
  const saveAd = useMutation({
    mutationFn: () => api("/ads", { method: "PUT", body: JSON.stringify([{ ...ad, amount: Number(ad.amount) }]) }),
    onSuccess: () => { setAd({ ...ad, amount: "" }); refresh(); },
  });

  return (
    <>
      <div className="toolbar"><h2>Giá vốn & chi phí quảng cáo</h2></div>
      {upload.error && <p className="error">{String(upload.error)}</p>}
      <div className="grid cols-2">
        <Card title="Giá vốn sản phẩm" sub="Bắt buộc để tính lời/lỗ. Khoá là barcode (SKU thống nhất cho 3 sàn). Upload CSV với cột barcode,cost_price"
          right={<label style={{ cursor: "pointer" }} className="muted">⬆ CSV<input type="file" accept=".csv" hidden onChange={(e) => e.target.files?.[0] && upload.mutate(e.target.files[0])} /></label>}>
          <Loading q={costs} />
          {costs.data && <Table rows={costs.data} cols={[
            { key: "sku", label: "Barcode", left: true },
            { key: "name", label: "Tên", left: true },
            { key: "cost_price", label: "Giá vốn", fmt: (v, r) => (
              <input style={{ width: 110, textAlign: "right" }} placeholder={v == null ? "chưa nhập" : String(v)}
                value={edits[r.sku] ?? ""} onChange={(e) => setEdits({ ...edits, [r.sku]: e.target.value.replace(/\D/g, "") })} />) },
          ]} />}
          <div style={{ marginTop: 12 }}>
            <button className="primary" disabled={!Object.values(edits).some(Boolean) || saveCosts.isPending} onClick={() => saveCosts.mutate()}>Lưu giá vốn</button>
          </div>
        </Card>
        <Card title="Chi phí quảng cáo" sub="Nhập theo ngày & sàn — được trừ vào lời/lỗ ròng">
          <div style={{ display: "flex", gap: 8, marginBottom: 12 }}>
            <input type="date" value={ad.day} onChange={(e) => setAd({ ...ad, day: e.target.value })} />
            <select value={ad.platform} onChange={(e) => setAd({ ...ad, platform: e.target.value })}>
              {PLATFORMS.map((p) => <option key={p} value={p}>{PF_LABEL[p]}</option>)}
            </select>
            <input placeholder="Số tiền" value={ad.amount} onChange={(e) => setAd({ ...ad, amount: e.target.value.replace(/\D/g, "") })} />
            <button className="primary" disabled={!ad.amount} onClick={() => saveAd.mutate()}>Thêm</button>
          </div>
          {ads.data && <Table rows={ads.data} cols={[
            { key: "day", label: "Ngày", left: true },
            { key: "platform", label: "Sàn", left: true, fmt: (v) => PF_LABEL[v] },
            { key: "amount", label: "Số tiền", fmt: vnd },
            { key: "platform", label: "", fmt: (_v, r) => <button onClick={() => api(`/ads/${r.day}/${r.platform}`, { method: "DELETE" }).then(refresh)}>Xoá</button> },
          ]} />}
        </Card>
      </div>
    </>
  );
}
