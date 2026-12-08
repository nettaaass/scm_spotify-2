/* catalog.js — Halaman Katalog Lagu (CRUD, cari, filter pemasok & negara, cek ketersediaan) */
"use strict";

let cache = [], supOpts = [];
$("#fCountry").innerHTML = countryOptions().map(o => `<option value="${o.value}">Negara: ${esc(o.label)}</option>`).join("");

function fields() {
  return [
    {name: "title", label: "Judul lagu", required: true, full: true},
    {name: "artist", label: "Nama artis", required: true},
    {name: "supplier_id", label: "Pemasok", type: "select", required: true, options: supOpts},
    {name: "album", label: "Album"},
    {name: "genre", label: "Genre"},
    {name: "duration_sec", label: "Durasi (detik)", type: "number", min: 1},
    {name: "release_year", label: "Tahun rilis", type: "number", min: 1900},
    {name: "isrc", label: "ISRC", full: true, help: "12 karakter, contoh IDNR02400001 (opsional, harus unik)"},
  ];
}
const dur = s => s ? `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}` : "";

async function load() {
  const p = new URLSearchParams({q: $("#q").value, supplier_id: $("#fSupplier").value,
    negara: $("#fCountry").value, tersedia: $("#fAvail").value});
  try { cache = (await api("GET", "/api/songs?" + p)).data; }
  catch (e) { toast(e.message, "error"); return; }
  $("#thAvail").textContent = "Ketersediaan " + $("#fCountry").value;
  $("#tbody").innerHTML = cache.length ? cache.map(s => {
    const k = s.ketersediaan;
    return `<tr><td><b>${esc(s.id)}</b></td><td>${esc(s.title)}</td><td>${esc(s.artist)}</td>
    <td>${esc(s.supplier_name)}<span class="sub">${esc(s.supplier_id)}</span></td>
    <td>${esc([s.album, s.genre, dur(s.duration_sec), s.release_year].filter(Boolean).join(" · "))}<span class="sub mono">${esc(s.isrc || "")}</span></td>
    <td>${pill(k.tersedia ? "tersedia" : "tidak tersedia")}<span class="sub">${esc(k.id_kontrak || k.alasan)}</span></td>
    <td><div class="actions"><button class="btn sm" data-cek="${esc(s.id)}">Cek</button>
      ${window.SCM.isManager ? `<button class="btn sm" data-edit="${esc(s.id)}">Edit</button>
      <button class="btn sm danger" data-del="${esc(s.id)}">Hapus</button>` : ""}</div></td></tr>`;
  }).join("") : `<tr><td colspan="7" class="empty">Tidak ada lagu yang cocok</td></tr>`;
  $$("[data-edit]").forEach(b => b.onclick = () => edit(cache.find(s => s.id === b.dataset.edit)));
  $$("[data-del]").forEach(b => b.onclick = () => del(b.dataset.del));
  $$("[data-cek]").forEach(b => b.onclick = () => cek(b.dataset.cek));
}

async function cek(id) {
  const country = $("#fCountry").value;
  try {
    const {data: d} = await api("GET", `/api/songs/${id}/availability?negara=${country}`);
    const k = d.kontrak;
    openForm({title: `Ketersediaan ${d.id_lagu} di ${d.negara}`, submitText: "Tutup",
      message: `<b>${esc(d.judul)}</b> — ${esc(d.artis)}<br>${pill(d.tersedia ? "tersedia" : "tidak tersedia")}
        <p>${esc(d.alasan)}</p>` + (k ? `<div class="notice">Kontrak <b>${esc(k.id_kontrak)}</b> · ${fmtDate(k.tanggal_mulai)} s/d ${fmtDate(k.tanggal_berakhir)}
        · Wilayah ${esc(k.wilayah.join(", "))} · ${pill(k.status)}</div>` : "") +
        `<p class="hint">Dicek pada ${fmtDate(d.tanggal_cek)}. Endpoint CRM: GET /v1/konten/${esc(d.id_lagu)}/ketersediaan?negara=${esc(d.negara)}</p>`,
      onSubmit: async () => {}});
  } catch (e) { toast(e.message, "error"); }
}
function add() {
  openForm({title: "Tambah lagu", fields: fields(), values: {supplier_id: $("#fSupplier").value || supOpts[0]?.value},
    onSubmit: async data => { const r = await api("POST", "/api/songs", data); toast(r.pesan + " (" + r.data.id + ")"); load(); }});
}
function edit(s) {
  openForm({title: "Edit lagu " + s.id, fields: fields(), values: s,
    onSubmit: async data => { const r = await api("PUT", "/api/songs/" + s.id, data); toast(r.pesan); load(); }});
}
async function del(id) {
  if (!await confirmDialog("Hapus lagu " + id + "?", "Lagu akan dihapus dari katalog.")) return;
  try { await run(null, () => api("DELETE", "/api/songs/" + id)); load(); } catch (e) {}
}

(async () => {
  try { supOpts = await supplierOptions(); } catch (e) {}
  $("#fSupplier").innerHTML = `<option value="">Semua pemasok</option>` + supOpts.map(o => `<option value="${esc(o.value)}">${esc(o.label)}</option>`).join("");
  if ($("#btnAdd")) $("#btnAdd").onclick = add;
  $("#q").oninput = debounce(load);
  ["#fSupplier", "#fCountry", "#fAvail"].forEach(s => $(s).onchange = load);
  load();
})();
