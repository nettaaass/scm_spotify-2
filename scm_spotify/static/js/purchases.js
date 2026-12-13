/* purchases.js — Halaman Pembelian Lisensi (ajukan / kirim ulang ke Keuangan, simulasi bayar, rincian) */
"use strict";

let cache = [];
const CAN_SUBMIT = ["belum diajukan", "gagal kirim", "ditolak"];

async function load() {
  let res;
  try { res = await api("GET", "/api/license-purchases?" + new URLSearchParams({status: $("#fStatus").value})); }
  catch (e) { toast(e.message, "error"); return; }
  cache = res.data;
  const ps = res.ringkasan.per_status;
  $("#bTotal").textContent = fmtRp(res.ringkasan.total_nominal);
  $("#bCount").textContent = res.ringkasan.jumlah_data + " tagihan";
  $("#bPending").textContent = fmtRp(ps["belum diajukan"].total + ps["gagal kirim"].total);
  $("#bPendingN").textContent = (ps["belum diajukan"].jumlah + ps["gagal kirim"].jumlah) + " data (" + ps["gagal kirim"].jumlah + " gagal kirim)";
  $("#bSubmitted").textContent = fmtRp(ps["diajukan"].total + ps["diproses"].total);
  $("#bSubmittedN").textContent = (ps["diajukan"].jumlah + ps["diproses"].jumlah) + " data menunggu Keuangan";
  $("#bPaid").textContent = fmtRp(ps["dibayar"].total);
  $("#bPaidN").textContent = ps["dibayar"].jumlah + " data";

  const mgr = window.SCM.isManager;
  $("#tbody").innerHTML = cache.length ? cache.map(b => {
    let act = `<button class="btn sm" data-detail="${esc(b.id)}">Detail</button>`;
    if (PDF_STATUSES.includes(b.payment_status))
      act = `<button class="btn sm icon" data-pdf="${esc(b.id)}" title="${PDF_TITLE}" aria-label="Unduh PDF ${esc(b.id)}">${icon("download")}</button>` + act;
    if (mgr && CAN_SUBMIT.includes(b.payment_status))
      act = `<button class="btn sm primary" data-submit="${esc(b.id)}">${b.payment_status === "belum diajukan" ? "Ajukan" : "Kirim ulang"}</button>` + act;
    if (mgr && window.SCM.mock && ["diajukan", "diproses"].includes(b.payment_status))
      act = `<button class="btn sm" data-pay="${esc(b.id)}">Simulasi bayar</button>` + act;
    return `<tr><td>${idTag(b.id)}<span class="sub">${fmtDate(b.created_at)}</span></td>
      <td><a class="mono" href="/negotiations?id=${encodeURIComponent(b.negotiation_id)}">${esc(b.negotiation_id)}</a><span class="sub">${esc(b.negotiation_type)}${b.old_license_id ? ` · <span class="mono">${esc(b.old_license_id)}</span>` : ""}</span></td>
      <td>${esc(b.supplier_name)}<span class="sub mono">${esc(b.supplier_id)}</span></td>
      <td>${idTag(b.license_id)}<span class="sub">${fmtDate(b.license_start_date)} – ${fmtDate(b.license_end_date)}</span></td>
      <td class="num"><b>${fmtRp(b.amount)}</b></td>
      <td>${pill(b.payment_status)}<span class="sub mono">${esc(b.payment_ref || b.finance_ref || "")}</span>
        ${b.last_error && b.payment_status === "gagal kirim" ? `<span class="sub" style="color:var(--red)">${esc(b.last_error)}</span>` : ""}</td>
      <td><div class="actions nowrap">${act}</div></td></tr>`;
  }).join("") : $("#fStatus").value
    ? emptyRow(7, "Tidak ada tagihan dengan status ini.", "search-x", `<button class="btn" data-reset>Hapus filter</button>`)
    : emptyRow(7, "Belum ada tagihan pembelian lisensi. Tagihan muncul setelah negosiasi berbiaya disetujui.", "shopping-bag",
      `<a class="btn" href="/negotiations">Buka negosiasi</a>`);
  $$("[data-reset]").forEach(x => x.onclick = () => { $("#fStatus").value = ""; load(); });

  $$("[data-submit]").forEach(b => b.onclick = async () => {
    try { await run(b, () => api("POST", `/api/license-purchases/${b.dataset.submit}/submit`)); } catch (e) {}
    load();
  });
  $$("[data-pay]").forEach(b => b.onclick = () => pay(b.dataset.pay));
  $$("[data-detail]").forEach(b => b.onclick = () => detail(cache.find(x => x.id === b.dataset.detail)));
  $$("[data-pdf]").forEach(b => b.onclick = () => downloadPdf(`/api/license-purchases/${encodeURIComponent(b.dataset.pdf)}/pdf`, `${b.dataset.pdf}.pdf`, b));
}

function detail(b) {
  openForm({title: "Rincian pembelian lisensi " + b.id, submitText: "Tutup", onSubmit: async () => {},
    message: `<div class="tablewrap"><table class="kv">
      <tr><td>Negosiasi</td><td><b>${esc(b.negotiation_id)}</b> (${esc(b.negotiation_type)}${b.old_license_id ? ", kontrak lama " + esc(b.old_license_id) : ""})</td></tr>
      <tr><td>Label</td><td>${esc(b.supplier_id)} — ${esc(b.supplier_name)}</td></tr>
      <tr><td>Kontrak baru</td><td>${esc(b.license_id)} · ${fmtDate(b.license_start_date)} – ${fmtDate(b.license_end_date)}
        · ${esc(b.license_territories)} · ${fmtRp(b.license_rate)}/putar</td></tr>
      <tr><td>Nominal</td><td><b>${fmtRp(b.amount)}</b></td></tr>
      <tr><td>Status pembayaran</td><td>${pill(b.payment_status)}</td></tr>
      <tr><td>Ref. Keuangan / pembayaran</td><td class="mono">${esc(b.finance_ref || "—")} / ${esc(b.payment_ref || "—")}</td></tr>
      <tr><td>Diajukan / dibayar</td><td>${fmtTime(b.submitted_at)} / ${fmtTime(b.paid_at)}</td></tr>
      <tr><td>Percobaan kirim</td><td>${b.submit_attempts}${b.last_error ? " · " + esc(b.last_error) : ""}</td></tr>
      <tr><td>Catatan</td><td>${esc(b.notes || "—")}</td></tr>
      ${pdfDetailRow(`/api/license-purchases/${encodeURIComponent(b.id)}/pdf`, b.payment_status)}
    </table></div>`});
  bindPdfDetail(`/api/license-purchases/${encodeURIComponent(b.id)}/pdf`, `${b.id}.pdf`);
}

function pay(id) {
  openForm({title: "Simulasi pembayaran oleh Keuangan (mock)", submitText: "Kirim status",
    message: `Mock Keuangan akan memanggil <span class="mono">PUT /v1/pembelian-lisensi/${esc(id)}/status</span> ke SCM.`,
    fields: [{name: "status", label: "Status pembayaran", type: "select", full: true,
      options: [{value: "dibayar", label: "Dibayar"}, {value: "diproses", label: "Diproses"}, {value: "ditolak", label: "Ditolak"}]}],
    onSubmit: async data => { const r = await api("POST", `/mock/keuangan/bayar-lisensi/${id}`, data); toast(r.pesan); load(); }});
}

if ($("#btnSubmitAll")) $("#btnSubmitAll").onclick = async e => {
  try { await run(e.target, () => api("POST", "/api/license-purchases/submit-pending")); } catch (err) {}
  load();
};
$("#fStatus").onchange = load;
load();
