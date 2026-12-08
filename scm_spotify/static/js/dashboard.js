/* dashboard.js — Halaman Dashboard */
"use strict";

const sel = $("#selCountry");
sel.innerHTML = countryOptions().map(o => `<option value="${o.value}">${esc(o.label)}</option>`).join("");
sel.onchange = load;

function bar(label, value, max, cls, text) {
  const pct = max ? Math.round(value / max * 100) : 0;
  return `<div class="barrow"><span>${esc(label)}</span><div class="track"><div class="fill ${cls}" style="width:${pct}%"></div></div><b>${text ?? value}</b></div>`;
}

async function load() {
  let d;
  try { d = (await api("GET", "/api/dashboard?negara=" + sel.value)).data; }
  catch (e) { toast(e.message, "error"); return; }

  $("#mSup").textContent = fmtNum(d.total_pemasok);
  $("#mSupHint").textContent = `${d.pemasok_aktif} aktif`;
  $("#mSong").textContent = fmtNum(d.total_lagu);
  $("#mAct").textContent = d.kontrak.aktif;
  $("#mExp").textContent = d.kontrak.hampir_habis;
  $("#mExpHint").textContent = `Berakhir ≤ ${d.ambang_hampir_habis} hari`;
  $("#mDead").textContent = d.kontrak.kedaluwarsa;
  $("#mNeg").textContent = d.negosiasi.aktif;
  $("#mNegHint").innerHTML = `<a href="/negotiations">${d.negosiasi.menunggu_persetujuan} menunggu persetujuan</a>`;
  $("#mBuy").textContent = d.pembelian_lisensi.menunggu_jumlah;
  $("#mBuyHint").innerHTML = `<a href="/purchases">${fmtRp(d.pembelian_lisensi.menunggu_total)} · ${d.pembelian_lisensi.belum_diajukan} belum diajukan</a>`;

  $("#tContracts").innerHTML = d.kontrak_perhatian.length ? d.kontrak_perhatian.map(l => `
    <tr><td><b>${esc(l.id)}</b></td><td>${esc(l.supplier_name)}</td>
    <td>${fmtDate(l.end_date)}<span class="sub">${l.sisa_hari >= 0 ? l.sisa_hari + " hari lagi" : "lewat " + (-l.sisa_hari) + " hari"}</span></td>
    <td>${pill(l.status)}</td>
    <td>${actionCell(l)}</td></tr>`).join("") : `<tr><td colspan="5" class="empty">Belum ada kontrak</td></tr>`;
  const attention = d.kontrak.hampir_habis + d.kontrak.kedaluwarsa;
  $("#expNotice").className = "notice" + (attention ? " warnbox" : "");
  $("#expNotice").textContent = attention
    ? `⚠ ${d.kontrak.hampir_habis} kontrak hampir habis dan ${d.kontrak.kedaluwarsa} kedaluwarsa. ` +
      (window.SCM.isManager ? `Klik "Buat negosiasi" untuk menugaskan pegawai SCM.` : "Manager akan menugaskan negosiasinya.")
    : "Tidak ada kontrak yang hampir habis atau kedaluwarsa.";

  const ps = d.royalti.per_status;
  const maxR = Math.max(1, ...Object.values(ps).map(v => v.total));
  const cls = {"dibayar": "green", "diajukan": "", "diproses": "amber", "belum diajukan": "", "gagal kirim": "red", "ditolak": "red"};
  $("#royBars").innerHTML = Object.entries(ps).filter(([k, v]) => v.jumlah > 0 || ["belum diajukan", "diajukan", "dibayar"].includes(k))
    .map(([k, v]) => bar(k.charAt(0).toUpperCase() + k.slice(1), v.total, maxR, cls[k], v.jumlah)).join("");
  $("#royTotal").innerHTML = `Total royalti tercatat: <b>${fmtRp(d.royalti.total_royalti)}</b> dari ${d.royalti.jumlah_data} perhitungan.
    Belum diajukan: <b>${fmtRp(ps["belum diajukan"].total + ps["gagal kirim"].total)}</b>.`;

  const av = d.ketersediaan, tot = av.tersedia + av.tidak_tersedia;
  $("#availBars").innerHTML = bar("Tersedia", av.tersedia, tot, "green") + bar("Tidak tersedia", av.tidak_tersedia, tot, "red");

  $("#feed").innerHTML = d.aktivitas.length ? d.aktivitas.map(a =>
    `<li><time>${fmtTime(a.created_at)}</time><span>${esc(a.message)}</span></li>`).join("") : `<li class="empty">Belum ada aktivitas</li>`;
  $("#miniLog").textContent = d.log_terbaru.length ? d.log_terbaru.map(l =>
    `[${l.created_at.slice(11)}] ${l.sender} → ${l.receiver}  ${l.method} ${l.endpoint}  ${l.status_code ?? "ERR"}  ${l.message || ""}`).join("\n")
    : "Belum ada komunikasi API.";

  $$("[data-neg]").forEach(b => b.onclick = () => openNegotiationForm({type: "perpanjangan", license_id: b.dataset.neg}));
}

const OPEN_NEG = ["ditugaskan", "berlangsung", "menunggu persetujuan", "berhasil"];
function actionCell(l) {
  if (l.negotiation_status && (OPEN_NEG.includes(l.negotiation_status) || !["hampir habis", "kedaluwarsa"].includes(l.status)))
    return `<a href="/negotiations?id=${encodeURIComponent(l.negotiation_id)}">${pill(l.negotiation_status)}</a>`;
  if (["hampir habis", "kedaluwarsa"].includes(l.status) && window.SCM.isManager)
    return `<button class="btn sm primary" data-neg="${esc(l.id)}">Buat negosiasi</button>`;
  return "—";
}
window.onNegotiationChanged = () => load();
load();
setInterval(load, 20000);
