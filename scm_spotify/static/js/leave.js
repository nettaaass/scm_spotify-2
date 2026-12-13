/* leave.js — Halaman Cuti (ajukan ke HRM + riwayat status dari HRM) */
"use strict";

const TYPES = [["tahunan", "Cuti tahunan"], ["sakit", "Sakit"], ["penting", "Keperluan penting"],
  ["melahirkan", "Melahirkan"], ["lainnya", "Lainnya"]];
const dayCount = (a, b) => a && b ? Math.round((new Date(b + "T00:00:00") - new Date(a + "T00:00:00")) / 864e5) + 1 : "";

async function load() {
  let res;
  try { res = await api("GET", "/api/leave"); }
  catch (e) {
    $("#tbody").innerHTML = emptyRow(6, e.message, "cloud-off", `<button class="btn" data-retry>${icon("refresh-cw")}Coba lagi</button>`);
    $$("[data-retry]").forEach(b => b.onclick = load);
    return;
  }
  const rows = res.data, st = s => rows.filter(c => s.includes(String(c.status).toLowerCase())).length;
  const decided = ["disetujui", "ditolak", "dibatalkan"];
  $("#vTotal").textContent = fmtNum(rows.length);
  $("#vDays").textContent = `${fmtNum(rows.filter(c => c.status === "disetujui").reduce((a, c) => a + (dayCount(c.tanggal_mulai, c.tanggal_selesai) || 0), 0))} hari cuti disetujui`;
  $("#vWait").textContent = fmtNum(rows.filter(c => !decided.includes(String(c.status).toLowerCase())).length);
  $("#vOk").textContent = fmtNum(st(["disetujui"]));
  $("#vNo").textContent = fmtNum(st(["ditolak"]));
  const label = Object.fromEntries(TYPES);
  $("#tbody").innerHTML = rows.length ? rows.map(c => `
    <tr><td>${c.id_cuti ? idTag(c.id_cuti) : `<span class="hint">Belum ada ID</span>`}<span class="sub">diajukan ${fmtTime(c.diajukan_pada)}</span></td>
    <td>${esc(label[c.jenis_cuti] || c.jenis_cuti)}</td>
    <td style="white-space:nowrap">${fmtDate(c.tanggal_mulai)}<span class="sub">s/d ${fmtDate(c.tanggal_selesai)}</span></td>
    <td class="num">${dayCount(c.tanggal_mulai, c.tanggal_selesai)}</td><td style="min-width:200px">${esc(c.alasan || "")}</td>
    <td>${pill(c.status, c.status === "diajukan" ? "Menunggu HRM" : "")}<span class="sub">${decided.includes(String(c.status).toLowerCase()) ? "Diputuskan HRM" : "Pengajuan terkirim ke HRM"}</span></td></tr>`).join("")
    : emptyRow(6, "Belum ada pengajuan cuti.", "calendar-days", `<button class="btn primary" data-add>${icon("plus")}Ajukan cuti</button>`);
  $$("[data-add]").forEach(b => b.onclick = () => $("#btnAdd").click());
}

$("#btnAdd").onclick = () => {
  const t = new Date(); t.setDate(t.getDate() + 7);
  const d = ymd(t);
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
