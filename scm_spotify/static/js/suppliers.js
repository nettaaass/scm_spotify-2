/* suppliers.js — Halaman Label (CRUD) */
"use strict";

let cache = [];
const FIELDS = [
  {name: "name", label: "Nama label / distributor", required: true, full: true},
  {name: "address", label: "Alamat", type: "textarea", required: true, full: true},
  {name: "bank_name", label: "Nama bank", required: true, placeholder: "BCA"},
  {name: "account_number", label: "Nomor rekening", required: true, placeholder: "1234567890"},
  {name: "account_holder", label: "Atas nama rekening", required: true},
  {name: "contact_email", label: "Email kontak", type: "email"},
  {name: "status", label: "Status", type: "select", options: [{value: "aktif", label: "Aktif"}, {value: "nonaktif", label: "Nonaktif"}]},
];

async function load() {
  const p = new URLSearchParams({q: $("#q").value, status: $("#fStatus").value});
  let all;
  try {
    [cache, all] = await Promise.all([api("GET", "/api/suppliers?" + p).then(r => r.data),
      api("GET", "/api/suppliers").then(r => r.data)]);
  } catch (e) { toast(e.message, "error"); return; }
  const sum = k => all.reduce((a, s) => a + (s[k] || 0), 0);
  $("#sTotal").textContent = fmtNum(all.length);
  $("#sActive").textContent = fmtNum(all.filter(s => s.status === "aktif").length);
  $("#sInactive").textContent = fmtNum(all.filter(s => s.status !== "aktif").length);
  $("#sSongs").textContent = fmtNum(sum("jumlah_lagu"));
  $("#sContracts").textContent = `${fmtNum(sum("jumlah_kontrak"))} kontrak lisensi`;
  const filtered = $("#q").value || $("#fStatus").value;
  $("#tbody").innerHTML = cache.length ? cache.map(s => `
    <tr><td>${idTag(s.id)}</td>
    <td><b>${esc(s.name)}</b><span class="sub">${esc(s.contact_email || "")}</span></td>
    <td style="min-width:200px">${esc(s.address)}</td>
    <td>${esc(s.bank_name)} · <span class="mono">${esc(s.account_number)}</span><span class="sub">a.n. ${esc(s.account_holder)}</span></td>
    <td class="num">${fmtNum(s.jumlah_lagu)}</td><td class="num">${fmtNum(s.jumlah_kontrak)}</td>
    <td>${pill(s.status)}</td>
    <td><div class="actions nowrap">${window.SCM.isManager ? `<button class="btn sm icon" data-edit="${esc(s.id)}" title="Edit ${esc(s.id)}" aria-label="Edit ${esc(s.id)}">${icon("pencil")}</button>
      <button class="btn sm danger icon" data-del="${esc(s.id)}" title="Hapus ${esc(s.id)}" aria-label="Hapus ${esc(s.id)}">${icon("trash-2")}</button>` : `<span class="hint">Hanya Manager</span>`}</div></td></tr>`).join("")
    : filtered ? emptyRow(8, "Tidak ada label yang cocok dengan pencarian.", "search-x", `<button class="btn" data-reset>Hapus filter</button>`)
    : emptyRow(8, "Belum ada label terdaftar.", "building-2", window.SCM.isManager ? `<button class="btn primary" data-add>${icon("plus")}Tambah label</button>` : "");
  $$("[data-reset]").forEach(b => b.onclick = () => { $("#q").value = ""; $("#fStatus").value = ""; load(); });
  $$("[data-add]").forEach(b => b.onclick = add);
  $$("[data-edit]").forEach(b => b.onclick = () => edit(cache.find(s => s.id === b.dataset.edit)));
  $$("[data-del]").forEach(b => b.onclick = () => del(b.dataset.del));
}

function add() {
  openForm({title: "Tambah label", fields: FIELDS, values: {status: "aktif"}, onSubmit: async data => {
    const r = await api("POST", "/api/suppliers", data); toast(r.pesan + " (" + r.data.id + ")"); load();
  }});
}
function edit(s) {
  openForm({title: "Edit label " + s.id, fields: FIELDS, values: s, onSubmit: async data => {
    const r = await api("PUT", "/api/suppliers/" + s.id, data); toast(r.pesan); load();
  }});
}
async function del(id) {
  if (!await confirmDialog("Hapus label " + id + "?", "Data label akan dihapus permanen.")) return;
  try { await run(null, () => api("DELETE", "/api/suppliers/" + id)); load(); } catch (e) {}
}

if ($("#btnAdd")) $("#btnAdd").onclick = add;
$("#q").oninput = debounce(load);
$("#fStatus").onchange = load;
load();
