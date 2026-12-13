/* catalog.js — Halaman Katalog Lagu (CRUD, cari, filter label & negara, cek ketersediaan) */
"use strict";

let cache = [], supOpts = [];
$("#fCountry").innerHTML = countryOptions().map(o => `<option value="${o.value}">Negara: ${esc(o.label)}</option>`).join("");

function fields() {
  return [
    {name: "title", label: "Judul lagu", required: true, full: true},
    {name: "artist", label: "Nama artis", required: true},
    {name: "supplier_id", label: "Label", type: "select", required: true, options: supOpts},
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
  const country = $("#fCountry").value;
  let all;
  try {
    [cache, all] = await Promise.all([api("GET", "/api/songs?" + p).then(r => r.data),
      api("GET", "/api/songs?negara=" + encodeURIComponent(country)).then(r => r.data)]);
  } catch (e) { toast(e.message, "error"); return; }
  const avail = all.filter(s => s.ketersediaan.tersedia).length;
  $("#kTotal").textContent = fmtNum(all.length);
  $("#kSup").textContent = `dari ${fmtNum(new Set(all.map(s => s.supplier_id)).size)} label`;
  $("#kAvailLabel").textContent = `Tersedia di ${country}`;
  $("#kAvail").textContent = fmtNum(avail);
  $("#kNoLabel").textContent = `Tidak tersedia di ${country}`;
  $("#kNo").textContent = fmtNum(all.length - avail);
  $("#thAvail").textContent = "Ketersediaan " + country;
  const filtered = $("#q").value || $("#fSupplier").value || $("#fAvail").value;
  $("#tbody").innerHTML = cache.length ? cache.map(s => {
    const k = s.ketersediaan;
    return `<tr><td><div class="cell">${cover(s.id, s.title)}<div><b>${esc(s.title)}</b>
      <span class="sub">${esc(s.artist)} · <span class="mono">${esc(s.id)}</span></span></div></div></td>
    <td>${esc(s.supplier_name)}<span class="sub mono">${esc(s.supplier_id)}</span></td>
    <td>${esc([s.album, s.genre, s.release_year].filter(Boolean).join(" · ") || "—")}<span class="sub mono">${esc(s.isrc || "")}</span></td>
    <td class="num"><span class="dur">${dur(s.duration_sec) || "—"}</span></td>
    <td>${pill(k.tersedia ? "tersedia" : "tidak tersedia")}<span class="sub">${k.id_kontrak ? `<span class="mono">${esc(k.id_kontrak)}</span>` : esc(k.alasan)}</span></td>
    <td><div class="actions nowrap"><button class="btn sm" data-cek="${esc(s.id)}">${icon("search")}Cek</button>
      ${window.SCM.isManager ? `<button class="btn sm icon" data-edit="${esc(s.id)}" title="Edit ${esc(s.id)}" aria-label="Edit ${esc(s.id)}">${icon("pencil")}</button>
      <button class="btn sm danger icon" data-del="${esc(s.id)}" title="Hapus ${esc(s.id)}" aria-label="Hapus ${esc(s.id)}">${icon("trash-2")}</button>` : ""}</div></td></tr>`;
  }).join("") : filtered ? emptyRow(6, "Tidak ada lagu yang cocok dengan filter.", "search-x", `<button class="btn" data-reset>Hapus filter</button>`)
    : emptyRow(6, "Katalog masih kosong.", "music-2", window.SCM.isManager ? `<button class="btn primary" data-add>${icon("plus")}Tambah lagu</button>` : "");
  $$("[data-reset]").forEach(b => b.onclick = () => { $("#q").value = ""; $("#fSupplier").value = ""; $("#fAvail").value = ""; load(); });
  $$("[data-add]").forEach(b => b.onclick = add);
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
      message: `<div class="cell" style="margin-bottom:14px">${cover(d.id_lagu, d.judul)}<div><b>${esc(d.judul)}</b><span class="sub">${esc(d.artis)}</span></div></div>
        ${pill(d.tersedia ? "tersedia" : "tidak tersedia")}
        <p>${esc(d.alasan)}</p>` + (k ? `<div class="notice">${icon("file-signature")}<span>Kontrak <b class="mono">${esc(k.id_kontrak)}</b> · ${fmtDate(k.tanggal_mulai)} s/d ${fmtDate(k.tanggal_berakhir)}
        · Wilayah ${esc(k.wilayah.join(", "))} · ${pill(k.status)}</span></div>` : "") +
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
  $("#fSupplier").innerHTML = `<option value="">Semua label</option>` + supOpts.map(o => `<option value="${esc(o.value)}">${esc(o.label)}</option>`).join("");
  if ($("#btnAdd")) $("#btnAdd").onclick = add;
  $("#q").oninput = debounce(load);
  ["#fSupplier", "#fCountry", "#fAvail"].forEach(s => $(s).onchange = load);
  load();
})();
