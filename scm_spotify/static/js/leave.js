/* leave.js — Halaman Cuti (ajukan ke HRM + riwayat status dari HRM) */
"use strict";

const TYPES = [["tahunan", "Cuti tahunan"], ["sakit", "Sakit"], ["penting", "Keperluan penting"],
  ["melahirkan", "Melahirkan"], ["lainnya", "Lainnya"]];
const dayCount = (a, b) => a && b ? Math.round((new Date(b + "T00:00:00") - new Date(a + "T00:00:00")) / 864e5) + 1 : "";

async function load() {
  let res;
  try { res = await api("GET", "/api/leave"); }
  catch (e) {
    $("#tbody").innerHTML = `<tr><td colspan="7" class="empty">${esc(e.message)}</td></tr>`;
    return;
  }
  $("#tbody").innerHTML = res.data.length ? res.data.map(c => `
    <tr><td><b>${esc(c.id_cuti || "—")}</b><span class="sub">${fmtTime(c.diajukan_pada)}</span></td>
    <td>${esc(c.jenis_cuti)}</td><td>${fmtDate(c.tanggal_mulai)}</td><td>${fmtDate(c.tanggal_selesai)}</td>
    <td class="num">${dayCount(c.tanggal_mulai, c.tanggal_selesai)}</td><td>${esc(c.alasan || "")}</td>
    <td>${pill(c.status)}</td></tr>`).join("")
    : `<tr><td colspan="7" class="empty">Belum ada pengajuan cuti</td></tr>`;
}

$("#btnAdd").onclick = () => {
  const t = new Date(); t.setDate(t.getDate() + 7);
  const d = t.toISOString().slice(0, 10);
  openForm({title: "Ajukan cuti ke HRM", submitText: "Ajukan",
    fields: [
      {name: "jenis_cuti", label: "Jenis cuti", type: "select", full: true, required: true, options: TYPES.map(([v, l]) => ({value: v, label: l}))},
      {name: "tanggal_mulai", label: "Tanggal mulai", type: "date", required: true},
      {name: "tanggal_selesai", label: "Tanggal selesai", type: "date", required: true},
      {name: "alasan", label: "Alasan", type: "textarea", full: true, required: true},
    ],
    values: {jenis_cuti: "tahunan", tanggal_mulai: d, tanggal_selesai: d},
    onSubmit: async data => {
      if (data.tanggal_selesai < data.tanggal_mulai) throw new Error("Tanggal selesai tidak boleh sebelum tanggal mulai");
      const r = await api("POST", "/api/leave", data);
      toast(`${r.pesan} (${r.data.id_cuti || "-"}, status ${r.data.status})`);
      load();
    }});
};
load();
