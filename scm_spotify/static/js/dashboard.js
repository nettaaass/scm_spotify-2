/* dashboard.js — Halaman Dashboard */
"use strict";

const sel = $("#selCountry");
sel.innerHTML = countryOptions().map(o => `<option value="${o.value}">${esc(o.label)}</option>`).join("");
sel.onchange = load;

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"];
const monthLabel = p => { const [y, m] = String(p).split("-"); return m ? `${MONTHS[+m - 1] || m} ${y.slice(2)}` : p; };
const ROY_STATUS = [["belum diajukan", "muted"], ["gagal kirim", "bad"], ["diajukan", "info"], ["diproses", "info"],
  ["dibayar", ""], ["ditolak", "bad"]];

async function load() {
  let d, roys = [];
  try {
    [d, roys] = await Promise.all([
      api("GET", "/api/dashboard?negara=" + sel.value).then(r => r.data),
      api("GET", "/api/royalties").then(r => r.data).catch(() => [])]);
  } catch (e) { toast(e.message, "error"); return; }
  const mgr = window.SCM.isManager;

  hero(d, roys);
  todo(d, mgr);

  // Katalog
  $("#mSup").innerHTML = `${fmtNum(d.pemasok_aktif)}<small> / ${fmtNum(d.total_pemasok)}</small>`;
  $("#mSupHint").textContent = `${fmtNum(d.total_pemasok - d.pemasok_aktif)} label nonaktif`;
  $("#mSong").textContent = fmtNum(d.total_lagu);
  $("#mSongHint").textContent = "Konten terdaftar di SCM";
  const av = d.ketersediaan, tot = av.tersedia + av.tidak_tersedia;
  $("#availBars").innerHTML = `<div class="meter">
    <div class="row"><div class="top"><span>Tersedia di ${esc(av.negara)}</span><b>${fmtNum(av.tersedia)} lagu</b></div>${progress(tot ? av.tersedia / tot * 100 : 0)}</div>
    <div class="row"><div class="top"><span>Tidak tersedia</span><b>${fmtNum(av.tidak_tersedia)} lagu</b></div>${progress(tot ? av.tidak_tersedia / tot * 100 : 0, "bad")}</div>
  </div>`;

  // Kontrak
  const k = d.kontrak;
  $("#mTotal").textContent = fmtNum(k.total);
  $("#mExpHint").textContent = `Hampir habis = berakhir ≤ ${d.ambang_hampir_habis} hari`;
  $("#mNeg").textContent = fmtNum(d.negosiasi.aktif);
  $("#mNegHint").innerHTML = `<a href="/negotiations">${fmtNum(d.negosiasi.menunggu_persetujuan)} menunggu persetujuan</a>`;
  const parts = [["Aktif", k.aktif, "c-ok"], ["Hampir habis", k.hampir_habis, "c-warn"], ["Kedaluwarsa", k.kedaluwarsa, "c-bad"],
    ["Belum berlaku", k.belum_berlaku, "c-muted"]];
  $("#licStack").innerHTML = parts.filter(p => p[1] > 0)
    .map(([, v, c]) => `<span class="${c}" style="width:${v / Math.max(1, k.total) * 100}%"></span>`).join("");
  $("#licLegend").innerHTML = parts.filter(p => p[1] > 0 || p[0] !== "Belum berlaku")
    .map(([l, v, c]) => `<span><i class="${c}"></i>${l} <b>${fmtNum(v)}</b></span>`).join("");

  const ng = d.negosiasi;
  $("#negFlow").innerHTML = [["Ditugaskan", ng.ditugaskan], ["Berlangsung", ng.berlangsung],
    ["Menunggu", ng.menunggu_persetujuan], ["Berhasil", ng.berhasil], ["Gagal", ng.gagal]]
    .map(([l, v]) => `<div title="Negosiasi ${l.toLowerCase()}"><b>${fmtNum(v)}</b><span>${l}</span></div>`).join("");

  // Tabel status kontrak
  $("#tContracts").innerHTML = d.kontrak_perhatian.length ? d.kontrak_perhatian.map(l => `
    <tr><td>${idTag(l.id)}</td><td style="min-width:130px">${esc(l.supplier_name)}</td>
    <td class="nowrap">${fmtDate(l.end_date)}</td>
    <td>${remainCell(l)}</td>
    <td class="nowrap">${pill(l.status)}${actionCell(l)}</td></tr>`).join("")
    : emptyRow(5, "Belum ada kontrak lisensi.", "file-signature", mgr ? `<a class="btn primary" href="/contracts">${icon("plus")}Tambah kontrak</a>` : "");

  // Status royalti
  const ps = d.royalti.per_status, all = Math.max(1, d.royalti.total_royalti);
  $("#royTotal").textContent = `${fmtNum(d.royalti.jumlah_data)} perhitungan`;
  $("#royBars").innerHTML = ROY_STATUS.filter(([s]) => ps[s] && (ps[s].jumlah > 0 || ["belum diajukan", "diajukan", "dibayar"].includes(s)))
    .map(([s, cls]) => `<div class="row"><div class="top">${pill(s)}<b>${fmtRp(ps[s].total)} <span class="hint">· ${ps[s].jumlah}</span></b></div>
      ${progress(ps[s].total / all * 100, cls)}</div>`).join("");
  topSongs(roys);

  // Aktivitas & log
  $("#feed").innerHTML = d.aktivitas.length ? d.aktivitas.map(a =>
    `<li><time>${esc(fmtTime(a.created_at).slice(5, 16))}</time><span>${esc(a.message)}</span></li>`).join("")
    : `<li class="empty">${emptyState("Belum ada aktivitas.", "activity")}</li>`;
  $("#miniLog").innerHTML = d.log_terbaru.length ? d.log_terbaru.map(l => {
    const c = l.status_code, cls = c == null ? "bad" : c < 300 ? "ok" : c < 500 ? "warn" : "bad";
    return `<li><time>${esc((l.created_at || "").slice(11, 19))}</time><span class="method ${esc(String(l.method).toLowerCase())}">${esc(l.method)}</span>
      <span class="ep mono" title="${esc(l.endpoint)}">${esc(l.endpoint)}<br><small>${esc(l.sender)} ke ${esc(l.receiver)}</small></span>
      <span class="code ${cls}">${c ?? "ERR"}</span></li>`;
  }).join("") : `<li class="empty">${emptyState("Belum ada komunikasi API.", "activity", `<a class="btn sm" href="/logs">Buka log API</a>`)}</li>`;

  $$("[data-neg]").forEach(b => b.onclick = () => openNegotiationForm({type: "perpanjangan", license_id: b.dataset.neg}));
}

function hero(d, roys) {
  const byPeriod = {};
  roys.forEach(r => {
    const p = byPeriod[r.period] ||= {total: 0, n: 0, paid: 0, sub: 0};
    p.total += r.amount; p.n += 1;
    if (r.payment_status === "dibayar") p.paid += r.amount;
    if (["diajukan", "diproses"].includes(r.payment_status)) p.sub += r.amount;
  });
  const periods = Object.keys(byPeriod).sort();
  const last = periods[periods.length - 1];
  if (!last) {
    $("#heroLabel").textContent = "Total royalti tercatat";
    $("#heroTotal").textContent = fmtRp(d.royalti.total_royalti);
    $("#heroLine").innerHTML = `<span>${fmtNum(d.royalti.jumlah_data)} perhitungan</span>`;
    $("#heroChart").className = "minichart empty";
    $("#heroChart").textContent = "Belum ada rekap pemutaran dari CRM";
    return;
  }
  const cur = byPeriod[last];
  $("#heroLabel").textContent = `Total royalti tercatat · periode ${monthLabel(last)}`;
  $("#heroTotal").textContent = fmtRp(cur.total);
  $("#heroLine").innerHTML = `
    <span class="k" style="--c:#5A6A62"><b>${fmtNum(cur.n)}</b> perhitungan</span>
    <span class="k" style="--c:var(--accent-bright)"><b>${fmtRp(cur.paid)}</b> dibayar</span>
    <span class="k" style="--c:#7FA3CC"><b>${fmtRp(cur.sub)}</b> diajukan</span>
    <span>Seluruh periode <b>${fmtRp(d.royalti.total_royalti)}</b></span>`;
  const shown = periods.slice(-8), max = Math.max(1, ...shown.map(p => byPeriod[p].total));
  $("#heroChart").className = "minichart";
  $("#heroChart").innerHTML = shown.map((p, i) => `<div class="col ${i === shown.length - 1 ? "last" : ""}" title="${esc(p)}: ${fmtRp(byPeriod[p].total)}">
    <div class="b" style="height:${Math.max(4, byPeriod[p].total / max * 100)}%"></div><span>${esc(monthLabel(p))}</span></div>`).join("");
}

function todo(d, mgr) {
  const k = d.kontrak, n = d.negosiasi, b = d.pembelian_lisensi;
  const rows = [
    {n: k.hampir_habis, cls: "warn", t: "Kontrak hampir habis", s: `Berakhir dalam ≤ ${d.ambang_hampir_habis} hari`, href: "/contracts"},
    {n: k.kedaluwarsa, cls: "bad", t: "Kontrak kedaluwarsa", s: "Lagu tidak dapat diputar", href: "/contracts"},
    mgr ? {n: n.menunggu_persetujuan, cls: "info", t: "Negosiasi menunggu persetujuan", s: "Perlu keputusan Anda", href: "/negotiations"}
      : {n: n.ditugaskan + n.berlangsung, cls: "info", t: "Tugas negosiasi aktif", s: `${n.ditugaskan} ditugaskan · ${n.berlangsung} berlangsung`, href: "/negotiations"},
    {n: b.belum_diajukan, cls: "", t: "Pembelian lisensi belum diajukan", s: `${fmtRp(b.menunggu_total)} menunggu Keuangan`, href: "/purchases"},
  ];
  const open = rows.reduce((a, r) => a + (r.n > 0 ? 1 : 0), 0);
  $("#todoInfo").textContent = open ? `${open} dari ${rows.length} butuh perhatian` : "Semua beres";
  $("#todo").innerHTML = rows.map(r => `<li><a href="${r.href}">
    <span class="n ${r.n > 0 ? r.cls : ""}">${fmtNum(r.n)}</span>
    <span class="t"><b>${esc(r.t)}</b><small>${esc(r.s)}</small></span>${icon("chevron-right")}</a></li>`).join("");
}

function topSongs(roys) {
  const by = {};
  roys.forEach(r => {
    const s = by[r.song_id] ||= {id: r.song_id, title: r.song_title, artist: r.song_artist, amount: 0, plays: 0};
    s.amount += r.amount; s.plays += r.play_count;
  });
  const top = Object.values(by).sort((a, b) => b.amount - a.amount).slice(0, 5);
  $("#topSongs").innerHTML = top.length ? top.map(s => `<li>${cover(s.id, s.title, "sm")}
    <span class="t"><b>${esc(s.title)}</b><small>${esc(s.artist)} · <span class="mono">${esc(s.id)}</span></small></span>
    <span class="amt">${fmtRp(s.amount)}<small>${fmtNum(s.plays)} putar</small></span></li>`).join("")
    : `<li class="empty">${emptyState("Belum ada royalti per lagu.", "music-2", `<a class="btn sm" href="/royalties">Buka royalti</a>`)}</li>`;
}

const OPEN_NEG = ["ditugaskan", "berlangsung", "menunggu persetujuan", "berhasil"];
function actionCell(l) {
  if (l.negotiation_status && (OPEN_NEG.includes(l.negotiation_status) || !["hampir habis", "kedaluwarsa"].includes(l.status)))
    return `<span class="sub"><a href="/negotiations?id=${encodeURIComponent(l.negotiation_id)}">Negosiasi ${esc(l.negotiation_status)}</a></span>`;
  if (["hampir habis", "kedaluwarsa"].includes(l.status) && window.SCM.isManager)
    return `<div style="margin-top:8px"><button class="btn sm primary" data-neg="${esc(l.id)}">Buat negosiasi</button></div>`;
  return "";
}
window.onNegotiationChanged = () => load();
load();
setInterval(load, 20000);
