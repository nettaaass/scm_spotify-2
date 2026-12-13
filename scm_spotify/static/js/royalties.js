/* royalties.js — Halaman Royalti (rekap CRM, perhitungan, ajukan ke Keuangan, kirim ulang, simulasi bayar) */
"use strict";

let cache = [], songs = [];
const CAN_SUBMIT = ["belum diajukan", "gagal kirim", "ditolak"];

async function load() {
  const p = new URLSearchParams({period: $("#fPeriod").value, supplier_id: $("#fSupplier").value, status: $("#fStatus").value});
  let res;
  try { res = await api("GET", "/api/royalties?" + p); } catch (e) { toast(e.message, "error"); return; }
  cache = res.data;
  const ps = res.ringkasan.per_status;
  $("#rTotal").textContent = fmtRp(res.ringkasan.total_royalti);
  $("#rCount").textContent = res.ringkasan.jumlah_data + " perhitungan";
  $("#rPending").textContent = fmtRp(ps["belum diajukan"].total + ps["gagal kirim"].total);
  $("#rPendingN").textContent = (ps["belum diajukan"].jumlah + ps["gagal kirim"].jumlah) + " data (" + ps["gagal kirim"].jumlah + " gagal kirim)";
  $("#rSubmitted").textContent = fmtRp(ps["diajukan"].total + ps["diproses"].total);
  $("#rSubmittedN").textContent = (ps["diajukan"].jumlah + ps["diproses"].jumlah) + " data menunggu Keuangan";
  $("#rPaid").textContent = fmtRp(ps["dibayar"].total);
  $("#rPaidN").textContent = ps["dibayar"].jumlah + " data";

  const cur = $("#fPeriod").value;
  $("#fPeriod").innerHTML = `<option value="">Semua periode</option>` +
    res.periode_tersedia.map(x => `<option ${x === cur ? "selected" : ""}>${esc(x)}</option>`).join("");

  $("#tbody").innerHTML = cache.length ? cache.map(r => {
    let act = `<button class="btn sm" data-detail="${esc(r.id)}">Detail</button>`;
    if (PDF_STATUSES.includes(r.payment_status))
      act = `<button class="btn sm icon" data-pdf="${esc(r.id)}" title="${PDF_TITLE}" aria-label="Unduh PDF ${esc(r.id)}">${icon("download")}</button>` + act;
    if (window.SCM.isManager && CAN_SUBMIT.includes(r.payment_status))
      act = `<button class="btn sm primary" data-submit="${esc(r.id)}">${r.payment_status === "belum diajukan" ? "Ajukan" : "Kirim ulang"}</button>` + act;
    if (window.SCM.mock && window.SCM.isManager && ["diajukan", "diproses"].includes(r.payment_status))
      act = `<button class="btn sm" data-pay="${esc(r.id)}">Simulasi bayar</button>` + act;
    return `<tr><td class="nowrap">${idTag(r.id)}<span class="sub"><span class="mono">${esc(r.period)}</span> · ${esc(r.country)}</span></td>
      <td style="min-width:200px"><div class="cell">${cover(r.song_id, r.song_title, "sm")}<div><b>${esc(r.song_title)}</b><span class="sub">${esc(r.song_artist)} · <span class="mono">${esc(r.song_id)}</span></span></div></div></td>
      <td style="min-width:150px">${esc(r.supplier_name)}<span class="sub mono">${esc(r.supplier_id)} · ${esc(r.license_id)}</span></td>
      <td class="num nowrap"><b>${fmtRp(r.amount)}</b><span class="sub">${fmtNum(r.play_count)} putar × ${fmtRp(r.rate)}</span></td>
      <td class="nowrap">${pill(r.payment_status)}<span class="sub mono">${esc(r.payment_ref || r.finance_ref || "")}</span>
        ${r.last_error && r.payment_status === "gagal kirim" ? `<span class="sub" style="color:var(--red);white-space:normal;max-width:220px">${esc(r.last_error)}</span>` : ""}</td>
      <td><div class="actions nowrap">${act}</div></td></tr>`;
  }).join("") : ($("#fPeriod").value || $("#fSupplier").value || $("#fStatus").value)
    ? emptyRow(6, "Tidak ada royalti yang cocok dengan filter.", "search-x", `<button class="btn" data-reset>Hapus filter</button>`)
    : emptyRow(6, "Belum ada data royalti. Terima rekap pemutaran dari CRM terlebih dahulu.", "receipt",
      `<button class="btn primary" data-recap>${icon("inbox")}${window.SCM.mock ? "Terima rekap CRM (mock)" : "Input rekap pemutaran"}</button>`);
  $$("[data-reset]").forEach(b => b.onclick = () => { ["#fPeriod", "#fSupplier", "#fStatus"].forEach(s => $(s).value = ""); load(); });
  $$("[data-recap]").forEach(b => b.onclick = recapForm);

  $$("[data-submit]").forEach(b => b.onclick = async () => {
    try { await run(b, () => api("POST", `/api/royalties/${b.dataset.submit}/submit`)); } catch (e) {}
    load();
  });
  $$("[data-pay]").forEach(b => b.onclick = () => pay(b.dataset.pay));
  $$("[data-detail]").forEach(b => b.onclick = () => detail(cache.find(r => r.id === b.dataset.detail)));
  $$("[data-pdf]").forEach(b => b.onclick = () => downloadPdf(`/api/royalties/${encodeURIComponent(b.dataset.pdf)}/pdf`, `${b.dataset.pdf}.pdf`, b));
}

function detail(r) {
  openForm({title: "Rincian royalti " + r.id, submitText: "Tutup", onSubmit: async () => {},
    message: `<div class="tablewrap"><table class="kv">
      <tr><td>Periode pemutaran</td><td><b>${esc(r.period)}</b></td></tr>
      <tr><td>Label</td><td>${esc(r.supplier_id)} — ${esc(r.supplier_name)}</td></tr>
      <tr><td>Lagu</td><td>${esc(r.song_id)} — ${esc(r.song_title)} (${esc(r.song_artist)})</td></tr>
      <tr><td>Negara</td><td>${esc(r.country)}</td></tr>
      <tr><td>Kontrak lisensi</td><td>${esc(r.license_id)}</td></tr>
      <tr><td>Perhitungan</td><td class="mono">${fmtNum(r.play_count)} × ${fmtRp(r.rate)} = <b>${fmtRp(r.amount)}</b></td></tr>
      <tr><td>Status pembayaran</td><td>${pill(r.payment_status)}</td></tr>
      <tr><td>Ref. Keuangan / pembayaran</td><td class="mono">${esc(r.finance_ref || "—")} / ${esc(r.payment_ref || "—")}</td></tr>
      <tr><td>Diajukan / dibayar</td><td>${fmtTime(r.submitted_at)} / ${fmtTime(r.paid_at)}</td></tr>
      <tr><td>Percobaan kirim</td><td>${r.submit_attempts}${r.last_error ? " · " + esc(r.last_error) : ""}</td></tr>
      ${pdfDetailRow(`/api/royalties/${encodeURIComponent(r.id)}/pdf`, r.payment_status)}
    </table></div>`});
  bindPdfDetail(`/api/royalties/${encodeURIComponent(r.id)}/pdf`, `${r.id}.pdf`);
}

function pay(id) {
  openForm({title: "Simulasi pembayaran oleh Keuangan (mock)", submitText: "Kirim status",
    message: `Mock Keuangan akan memanggil <span class="mono">PUT /v1/royalti/${esc(id)}/status</span> ke SCM.`,
    fields: [{name: "status", label: "Status pembayaran", type: "select", full: true,
      options: [{value: "dibayar", label: "Dibayar"}, {value: "diproses", label: "Diproses"}, {value: "ditolak", label: "Ditolak"}]}],
    onSubmit: async data => { const r = await api("POST", `/mock/keuangan/bayar/${id}`, data); toast(r.pesan); load(); }});
}

function recapForm() {
  const now = new Date(); now.setMonth(now.getMonth() - 1);
  openForm({title: window.SCM.mock ? "Simulasi rekap pemutaran dari CRM" : "Input rekap pemutaran",
    message: window.SCM.mock ? `Mock CRM akan mengirim <span class="mono">POST /v1/pemutaran/rekap</span> ke SCM.` :
      `Data dikirim ke <span class="mono">POST /v1/pemutaran/rekap</span> (normalnya dikirim otomatis oleh CRM).`,
    fields: [
      {name: "periode", label: "Periode pemutaran", type: "month", required: true},
      {name: "negara", label: "Negara", type: "select", options: countryOptions()},
      {name: "id_lagu", label: "Lagu", type: "select", full: true, options: songs.map(s => ({value: s.id, label: `${s.id} — ${s.title} (${s.supplier_name})`}))},
      {name: "jumlah_pemutaran", label: "Jumlah pemutaran", type: "number", min: 1, required: true, full: true},
    ],
    values: {periode: ymd(now).slice(0, 7), negara: "ID", jumlah_pemutaran: 10000},
    onSubmit: async d => {
      const body = {periode: d.periode, items: [{id_lagu: d.id_lagu, negara: d.negara, jumlah_pemutaran: Number(d.jumlah_pemutaran)}]};
      let scm;
      if (window.SCM.mock) {
        const r = await api("POST", "/mock/crm/kirim-rekap", body);
        scm = r.data.respons_scm;
      } else {
        scm = await api("POST", "/v1/pemutaran/rekap", body).catch(e => e.data);
      }
      const det = scm.data || scm.detail || {};
      if (det.diterima && det.diterima.length) {
        const a = det.diterima[0];
        toast(`Rekap diterima: ${fmtNum(a.jumlah_pemutaran)} × ${fmtRp(a.tarif_per_pemutaran)} = ${fmtRp(a.total_royalti)} (${a.id_royalti})`);
      } else {
        throw new Error((det.ditolak && det.ditolak[0] ? det.ditolak[0].alasan : scm.pesan) || "Rekap ditolak");
      }
      load();
    }});
}

$("#btnRecap").onclick = recapForm;
if ($("#btnSubmitAll")) $("#btnSubmitAll").onclick = async e => {
  try { await run(e.target, () => api("POST", "/api/royalties/submit-pending")); } catch (err) {}
  load();
};
["#fPeriod", "#fSupplier", "#fStatus"].forEach(s => $(s).onchange = load);

(async () => {
  try {
    const opts = await supplierOptions();
    $("#fSupplier").innerHTML = `<option value="">Semua label</option>` + opts.map(o => `<option value="${esc(o.value)}">${esc(o.label)}</option>`).join("");
    songs = (await api("GET", "/api/songs")).data;
  } catch (e) {}
  load();
})();
