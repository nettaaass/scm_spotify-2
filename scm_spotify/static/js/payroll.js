/* payroll.js — Halaman Gaji Saya (data dari Keuangan, tidak disimpan di SCM) */
"use strict";

const slipUrl = periode => `/api/payroll/${encodeURIComponent(periode)}/pdf`;

(async () => {
  let res;
  try { res = await api("GET", "/api/payroll"); }
  catch (e) {
    $("#tbody").innerHTML = `<tr><td colspan="7" class="empty">${esc(e.message)}</td></tr>`;
    return;
  }
  const rows = res.data;
  const last = rows[0];
  if (last) {
    $("#pLast").textContent = fmtRp(last.total);
    $("#pLastHint").textContent = "Periode " + last.periode;
    $("#pBase").textContent = fmtRp(last.gaji_pokok);
    $("#pAllow").textContent = fmtRp(last.tunjangan);
    $("#pCut").textContent = fmtRp(last.potongan);
  }
  $("#tbody").innerHTML = rows.length ? rows.map(p => `
    <tr><td><b>${esc(p.periode)}</b></td><td class="num">${fmtRp(p.gaji_pokok)}</td><td class="num">${fmtRp(p.tunjangan)}</td>
    <td class="num">${fmtRp(p.potongan)}</td><td class="num"><b>${fmtRp(p.total)}</b></td><td>${pill(p.status_bayar)}</td>
    <td><div class="actions">
      <button type="button" class="btn sm" data-slip="${esc(p.periode)}">Unduh slip (PDF)</button>
      <a class="btn sm" href="${slipUrl(p.periode)}?lihat=1" target="_blank" rel="noopener">Lihat</a>
    </div></td></tr>`).join("")
    : `<tr><td colspan="7" class="empty">Belum ada data gaji dari Keuangan</td></tr>`;
  $$("[data-slip]").forEach(b => b.onclick = () =>
    downloadPdf(slipUrl(b.dataset.slip), `slip-gaji-${res.id_pegawai || "saya"}-${b.dataset.slip}.pdf`, b));
})();
