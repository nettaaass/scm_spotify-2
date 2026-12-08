/* payroll.js — Halaman Gaji Saya (data dari Keuangan, tidak disimpan di SCM) */
"use strict";

(async () => {
  let res;
  try { res = await api("GET", "/api/payroll"); }
  catch (e) {
    $("#tbody").innerHTML = `<tr><td colspan="6" class="empty">${esc(e.message)}</td></tr>`;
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
    <td class="num">${fmtRp(p.potongan)}</td><td class="num"><b>${fmtRp(p.total)}</b></td><td>${pill(p.status_bayar)}</td></tr>`).join("")
    : `<tr><td colspan="6" class="empty">Belum ada data gaji dari Keuangan</td></tr>`;
})();
