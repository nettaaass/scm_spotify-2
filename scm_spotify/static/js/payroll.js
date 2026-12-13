/* payroll.js — Halaman Gaji Saya (data dari Keuangan, tidak disimpan di SCM) */
"use strict";

const slipUrl = periode => `/api/payroll/${encodeURIComponent(periode)}/pdf`;

(async () => {
  let res;
  try { res = await api("GET", "/api/payroll"); }
  catch (e) {
    $("#tbody").innerHTML = emptyRow(7, e.message, "cloud-off", `<button class="btn" onclick="location.reload()">${icon("refresh-cw")}Coba lagi</button>`);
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
    <tr><td><span class="id">${esc(p.periode)}</span></td><td class="num">${fmtRp(p.gaji_pokok)}</td><td class="num">${fmtRp(p.tunjangan)}</td>
    <td class="num">${fmtRp(p.potongan)}</td><td class="num"><b>${fmtRp(p.total)}</b></td><td>${pill(p.status_bayar)}</td>
    <td><div class="actions">
      <button type="button" class="btn sm" data-slip="${esc(p.periode)}">${icon("download")}Unduh slip (PDF)</button>
      <a class="btn sm" href="${slipUrl(p.periode)}?lihat=1" target="_blank" rel="noopener">${icon("eye")}Lihat</a>
    </div></td></tr>`).join("")
    : emptyRow(7, "Belum ada data gaji dari Keuangan.", "wallet");
  $$("[data-slip]").forEach(b => b.onclick = () =>
    downloadPdf(slipUrl(b.dataset.slip), `slip-gaji-${res.id_pegawai || "saya"}-${b.dataset.slip}.pdf`, b));
})();
