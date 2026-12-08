/* suppliers.js — Halaman Pemasok (CRUD) */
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
  try { cache = (await api("GET", "/api/suppliers?" + p)).data; }
  catch (e) { toast(e.message, "error"); return; }
  $("#tbody").innerHTML = cache.length ? cache.map(s => `
    <tr><td><b>${esc(s.id)}</b></td>
    <td>${esc(s.name)}<span class="sub">${esc(s.contact_email || "")}</span></td>
    <td>${esc(s.address)}</td>
    <td>${esc(s.bank_name)} · <span class="mono">${esc(s.account_number)}</span><span class="sub">a.n. ${esc(s.account_holder)}</span></td>
    <td class="num">${s.jumlah_lagu}</td><td class="num">${s.jumlah_kontrak}</td>
    <td>${pill(s.status)}</td>
    <td><div class="actions">${window.SCM.isManager ? `<button class="btn sm" data-edit="${esc(s.id)}">Edit</button>
      <button class="btn sm danger" data-del="${esc(s.id)}">Hapus</button>` : "—"}</div></td></tr>`).join("")
    : `<tr><td colspan="8" class="empty">Tidak ada pemasok yang cocok</td></tr>`;
  $$("[data-edit]").forEach(b => b.onclick = () => edit(cache.find(s => s.id === b.dataset.edit)));
  $$("[data-del]").forEach(b => b.onclick = () => del(b.dataset.del));
}

function add() {
  openForm({title: "Tambah pemasok", fields: FIELDS, values: {status: "aktif"}, onSubmit: async data => {
    const r = await api("POST", "/api/suppliers", data); toast(r.pesan + " (" + r.data.id + ")"); load();
  }});
}
function edit(s) {
  openForm({title: "Edit pemasok " + s.id, fields: FIELDS, values: s, onSubmit: async data => {
    const r = await api("PUT", "/api/suppliers/" + s.id, data); toast(r.pesan); load();
  }});
}
async function del(id) {
  if (!await confirmDialog("Hapus pemasok " + id + "?", "Data pemasok akan dihapus permanen.")) return;
  try { await run(null, () => api("DELETE", "/api/suppliers/" + id)); load(); } catch (e) {}
}

if ($("#btnAdd")) $("#btnAdd").onclick = add;
$("#q").oninput = debounce(load);
$("#fStatus").onchange = load;
load();
