/* contracts.js — Halaman Kontrak Lisensi (CRUD oleh Manager, notifikasi, status negosiasi, buat negosiasi) */
"use strict";

let cache = [], supOpts = [], songs = [];
const ACTIVE_NEG = ["ditugaskan", "berlangsung", "menunggu persetujuan"];

function fields(values) {
  const sup = values.supplier_id || supOpts[0]?.value;
  const songOpts = [{value: "", label: "Semua lagu milik pemasok (blanket)"},
    ...songs.filter(s => s.supplier_id === sup).map(s => ({value: s.id, label: `${s.id} — ${s.title}`}))];
  return [
    {name: "supplier_id", label: "Pemasok", type: "select", required: true, options: supOpts, full: true},
    {name: "song_id", label: "Cakupan lagu", type: "select", options: songOpts, full: true,
      help: "Kontrak khusus lagu diprioritaskan daripada kontrak blanket"},
    {name: "start_date", label: "Tanggal mulai", type: "date", required: true},
    {name: "end_date", label: "Tanggal berakhir", type: "date", required: true},
    {name: "territories", label: "Wilayah lisensi", required: true, placeholder: "ID,MY,SG",
      help: "Kode negara ISO 2 huruf dipisah koma, atau WW untuk seluruh dunia"},
    {name: "royalty_rate", label: "Tarif royalti per pemutaran (Rp)", type: "number", step: "0.01", min: 0.01, required: true},
    {name: "notes", label: "Catatan", type: "textarea", full: true},
  ];
}

function openLicenseForm(title, values, onSubmit) {
  openForm({title, fields: fields(values), values, onSubmit});
  // perbarui pilihan lagu saat pemasok diganti
  const supSel = $('#modalBody [name="supplier_id"]');
  supSel.onchange = () => {
    const songSel = $('#modalBody [name="song_id"]');
    const opts = fields({supplier_id: supSel.value})[1].options;
    songSel.innerHTML = opts.map(o => `<option value="${esc(o.value)}">${esc(o.label)}</option>`).join("");
  };
}

function negCell(l) {
  const parts = [];
  if (l.negotiation_status)
    parts.push(`<a href="/negotiations?id=${encodeURIComponent(l.negotiation_id)}">${pill(l.negotiation_status)}</a><span class="sub">${esc(l.negotiation_id)}</span>`);
  if (l.source_negotiation_id)
    parts.push(`<span class="sub">Hasil ${esc(l.source_negotiation_id)}</span>`);
  return parts.join("") || `<span class="sub">—</span>`;
}

function needsNegotiation(l) {
  return ["hampir habis", "kedaluwarsa"].includes(l.status) && !ACTIVE_NEG.includes(l.negotiation_status)
    && l.negotiation_status !== "berhasil";
}

async function load() {
  const p = new URLSearchParams({q: $("#q").value, supplier_id: $("#fSupplier").value, status: $("#fStatus").value});
  let all, negs = [];
  try {
    [cache, all, negs] = await Promise.all([
      api("GET", "/api/licenses?" + p).then(r => r.data),
      api("GET", "/api/licenses").then(r => r.data),
      api("GET", "/api/negotiations").then(r => r.data)]);
  } catch (e) { toast(e.message, "error"); return; }
  const count = st => all.filter(l => l.status === st).length;
  $("#cAct").textContent = count("aktif");
  $("#cExp").textContent = count("hampir habis");
  $("#cDead").textContent = count("kedaluwarsa");
  $("#cNeg").textContent = negs.filter(n => ACTIVE_NEG.includes(n.status)).length;

  const todo = all.filter(needsNegotiation);
  const notif = $("#notif");
  notif.hidden = !todo.length;
  notif.innerHTML = todo.length ? "⚠ <b>Perlu negosiasi:</b> " + todo.map(l =>
    `${esc(l.id)} (${esc(l.supplier_name)}) ${l.status === "hampir habis"
      ? `berakhir ${fmtDate(l.end_date)} — ${l.sisa_hari} hari lagi` : `kedaluwarsa sejak ${fmtDate(l.end_date)}`}`).join("; ") : "";

  const mgr = window.SCM.isManager;
  $("#tbody").innerHTML = cache.length ? cache.map(l => `
    <tr><td><b>${esc(l.id)}</b><span class="sub">${esc(l.notes || "")}</span></td>
    <td>${esc(l.supplier_name)}<span class="sub">${esc(l.supplier_id)}</span></td>
    <td>${l.song_id ? esc(l.song_id + " — " + (l.song_title || "")) : "Semua lagu"}</td>
    <td>${fmtDate(l.start_date)} – ${fmtDate(l.end_date)}<span class="sub">${l.sisa_hari >= 0 ? l.sisa_hari + " hari lagi" : "berakhir " + (-l.sisa_hari) + " hari lalu"}</span></td>
    <td>${esc(l.wilayah.join(", "))}</td>
    <td class="num">${fmtRp(l.royalty_rate)}</td>
    <td>${pill(l.status)}</td>
    <td>${negCell(l)}</td>
    <td><div class="actions">${mgr ? `${needsNegotiation(l) ? `<button class="btn sm primary" data-neg="${esc(l.id)}">Buat negosiasi</button>` : ""}
      <button class="btn sm" data-edit="${esc(l.id)}">Edit</button>
      <button class="btn sm danger" data-del="${esc(l.id)}">Hapus</button>` : "—"}</div></td></tr>`).join("")
    : `<tr><td colspan="9" class="empty">Tidak ada kontrak yang cocok</td></tr>`;

  $$("[data-edit]").forEach(b => b.onclick = () => {
    const l = cache.find(x => x.id === b.dataset.edit);
    openLicenseForm("Edit kontrak " + l.id, {...l, song_id: l.song_id || ""}, async data => {
      const r = await api("PUT", "/api/licenses/" + l.id, data); toast(r.pesan); load();
    });
  });
  $$("[data-del]").forEach(b => b.onclick = async () => {
    if (!await confirmDialog("Hapus kontrak " + b.dataset.del + "?", "Kontrak yang sudah dipakai untuk royalti atau negosiasi tidak dapat dihapus.")) return;
    try { await run(null, () => api("DELETE", "/api/licenses/" + b.dataset.del)); load(); } catch (e) {}
  });
  $$("[data-neg]").forEach(b => b.onclick = () => openNegotiationForm({type: "perpanjangan", license_id: b.dataset.neg}));
}

window.onNegotiationChanged = () => load();

(async () => {
  try {
    supOpts = await supplierOptions();
    songs = (await api("GET", "/api/songs")).data;
  } catch (e) {}
  $("#fSupplier").innerHTML = `<option value="">Semua pemasok</option>` + supOpts.map(o => `<option value="${esc(o.value)}">${esc(o.label)}</option>`).join("");
  const add = $("#btnAdd");
  if (add) add.onclick = () => {
    const t = new Date(), y = new Date(t); y.setFullYear(t.getFullYear() + 1);
    openLicenseForm("Tambah kontrak lisensi", {supplier_id: supOpts[0]?.value, song_id: "",
      start_date: t.toISOString().slice(0, 10), end_date: y.toISOString().slice(0, 10), territories: "ID", royalty_rate: 50},
      async data => { const r = await api("POST", "/api/licenses", data); toast(r.pesan + " (" + r.data.id + ")"); load(); });
  };
  const q = new URLSearchParams(location.search).get("q");
  if (q) $("#q").value = q;
  $("#q").oninput = debounce(load);
  ["#fSupplier", "#fStatus"].forEach(s => $(s).onchange = load);
  load();
})();
