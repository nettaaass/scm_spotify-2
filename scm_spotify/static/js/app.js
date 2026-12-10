/* app.js — Helper bersama frontend SCM Spotify (fetch API, toast, modal form, format, notifikasi, form negosiasi). */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];

function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
}
const fmtNum = n => Number(n || 0).toLocaleString("id-ID");
const fmtRp = n => "Rp" + Number(n || 0).toLocaleString("id-ID", {maximumFractionDigits: 2});
// Tanggal lokal "YYYY-MM-DD". Jangan pakai toISOString(): itu UTC, di WIB (UTC+7) tanggalnya bisa mundur sehari.
const ymd = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const fmtDate = s => {
  if (!s) return "—";
  const d = new Date(s.length <= 10 ? s + "T00:00:00" : s.replace(" ", "T"));
  return isNaN(d) ? s : d.toLocaleDateString("id-ID", {day: "2-digit", month: "short", year: "numeric"});
};
const fmtTime = s => s ? s.replace("T", " ").slice(0, 19) : "—";

/* ---------- API ---------- */
async function api(method, url, body) {
  const opt = {method, headers: {"Accept": "application/json"}, credentials: "same-origin"};
  if (body !== undefined) { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
  let res, data;
  try { res = await fetch(url, opt); } catch (e) { throw new Error("Tidak dapat terhubung ke server SCM"); }
  if (res.status === 401 && url.startsWith("/api")) { location.href = "/login?next=" + encodeURIComponent(location.pathname); }
  try { data = await res.json(); } catch (e) { data = {pesan: "Respons server tidak valid (" + res.status + ")"}; }
  if (!res.ok) { const err = new Error(data.pesan || ("Error " + res.status)); err.status = res.status; err.data = data; throw err; }
  return data;
}

/* ---------- Toast ---------- */
function toast(msg, type = "ok") {
  const el = document.createElement("div");
  el.className = "toast " + (type === "ok" ? "" : type);
  el.textContent = msg;
  $("#toasts").appendChild(el);
  setTimeout(() => el.remove(), type === "error" ? 6500 : 4000);
}
async function run(btn, fn, okMsg) {
  if (btn) btn.disabled = true;
  try { const r = await fn(); toast(okMsg || r?.pesan || "Berhasil"); return r; }
  catch (e) { toast(e.message, "error"); throw e; }
  finally { if (btn) btn.disabled = false; }
}

/* ---------- Status pill ---------- */
const PILL = {
  "aktif": "ok", "nonaktif": "neutral", "hampir habis": "warn", "kedaluwarsa": "bad", "belum berlaku": "info",
  "belum diajukan": "neutral", "gagal kirim": "bad", "diajukan": "info", "diproses": "warn", "dibayar": "ok", "ditolak": "bad",
  "tersedia": "ok", "tidak tersedia": "bad",
  "ditugaskan": "info", "berlangsung": "warn", "menunggu persetujuan": "warn", "berhasil": "ok", "gagal": "bad",
  "dibatalkan": "neutral", "cuti": "warn", "disetujui": "ok", "manager": "info", "pegawai": "neutral",
  "baru": "info", "dikerjakan": "warn", "selesai": "ok",   // status tugas di HRM
};
const pill = (status, label) => `<span class="pill ${PILL[status] || "neutral"}">${esc(label || status.charAt(0).toUpperCase() + status.slice(1))}</span>`;

/* ---------- Modal form ---------- */
const modal = {bg: null, onSubmit: null};
function closeModal() { modal.bg.classList.remove("show"); modal.onSubmit = null; }

function openForm({title, fields = [], values = {}, submitText = "Simpan", danger = false, message = "", onSubmit}) {
  modal.bg = $("#modalBg");
  $("#modalTitle").textContent = title;
  $("#modalErr").textContent = "";
  const ok = $("#modalOk");
  ok.textContent = submitText;
  ok.className = "btn " + (danger ? "danger" : "primary");
  let html = message ? `<p style="margin:0 0 6px;font-size:13px">${message}</p>` : "";
  if (fields.length) {
    html += '<div class="formgrid">' + fields.map(f => {
      const v = values[f.name] ?? f.value ?? "";
      const req = f.required ? "required" : "";
      let input;
      if (f.type === "select") {
        input = `<select name="${f.name}" ${req}>${(f.options || []).map(o =>
          `<option value="${esc(o.value)}" ${String(o.value) === String(v) ? "selected" : ""} ${o.disabled ? "disabled" : ""}>${esc(o.label)}</option>`).join("")}</select>`;
      } else if (f.type === "textarea") {
        input = `<textarea name="${f.name}" rows="2" ${req}>${esc(v)}</textarea>`;
      } else {
        input = `<input name="${f.name}" type="${f.type || "text"}" value="${esc(v)}" ${req}
          ${f.step ? `step="${f.step}"` : ""} ${f.min !== undefined ? `min="${f.min}"` : ""} placeholder="${esc(f.placeholder || "")}">`;
      }
      return `<div class="field ${f.full ? "full" : ""}" data-field="${f.name}"><label>${esc(f.label)}${f.required ? " *" : ""}</label>${input}${f.help ? `<small>${esc(f.help)}</small>` : ""}</div>`;
    }).join("") + "</div>";
  }
  $("#modalBody").innerHTML = html;
  modal.onSubmit = onSubmit;
  modal.bg.classList.add("show");
  const first = $("#modalBody input, #modalBody select");
  if (first) setTimeout(() => first.focus(), 50);
}

function confirmDialog(title, message, okText = "Hapus") {
  return new Promise(resolve => {
    openForm({title, message, submitText: okText, danger: true, onSubmit: async () => resolve(true)});
    modal.cancel = () => resolve(false);
  });
}

document.addEventListener("DOMContentLoaded", () => {
  modal.bg = $("#modalBg");
  if (!modal.bg) return;
  $("#modalCancel").onclick = () => { modal.cancel && modal.cancel(); modal.cancel = null; closeModal(); };
  modal.bg.addEventListener("click", e => { if (e.target === modal.bg) $("#modalCancel").click(); });
  document.addEventListener("keydown", e => { if (e.key === "Escape" && modal.bg.classList.contains("show")) $("#modalCancel").click(); });
  $("#modalForm").addEventListener("submit", async e => {
    e.preventDefault();
    if (!modal.onSubmit) return;
    const data = {};
    $$("#modalBody [name]").forEach(el => { data[el.name] = el.value.trim(); });
    const btn = $("#modalOk");
    btn.disabled = true; $("#modalErr").textContent = "";
    try { await modal.onSubmit(data); modal.cancel = null; closeModal(); }
    catch (err) { $("#modalErr").textContent = err.message; }
    finally { btn.disabled = false; }
  });

  loadConnections();
  setInterval(loadConnections, 30000);
  loadBadge();
  initBell();

  const reset = $("#btnReset");
  if (reset) reset.onclick = async e => {
    e.preventDefault();
    if (!await confirmDialog("Reset data demo?",
      "Semua data SCM (pemasok, lagu, kontrak, negosiasi, royalti, pembelian lisensi, notifikasi, dan log API) " +
      "dikembalikan ke data awal. Akun login tetap memakai password dari .env. Data di sistem CRM, HRM, dan " +
      "Keuangan tidak ikut berubah. Tindakan ini tidak bisa dibatalkan.", "Reset data")) return;
    reset.classList.add("loading");
    try {
      await api("POST", "/v1/demo/reset");
      toast("Data demo SCM direset ke data awal");
      setTimeout(() => location.reload(), 800);
    } catch (err) {
      reset.classList.remove("loading");
      toast(err.message, "error");
    }
  };
});

/* ---------- Status koneksi CRM / HRM / Keuangan ---------- */
async function loadConnections() {
  try {
    const {data} = await api("GET", "/api/connections");
    Object.entries(data).forEach(([sys, st]) => {
      const el = $(`.status[data-sys="${sys}"]`);
      if (!el) return;
      const cls = !st.online ? "off" : (st.mock ? "mock" : "on");
      const label = st.status === "belum dikonfigurasi" ? "belum dikonfigurasi"
        : st.online ? ("terhubung" + (st.mock ? " (mock)" : "")) : "tidak terhubung";
      el.innerHTML = `<i class="dot ${cls}"></i>${sys}: ${label}`;
      el.title = (st.url || "URL belum diatur di .env") + (st.aktivitas_terakhir ? "\nAktivitas terakhir: " + st.aktivitas_terakhir : "");
    });
    window.SCM.connections = data;
  } catch (e) { /* abaikan */ }
}

async function loadBadge() {
  try {
    const b = $("#navBadge");
    if (b) {
      const {total} = await api("GET", "/api/licenses/notifications");
      b.hidden = !(total > 0); b.textContent = total; b.title = total + " kontrak perlu dinegosiasikan";
    }
    const nb = $("#navNegBadge");
    if (nb) {
      const {data} = await api("GET", "/api/negotiations");
      const todo = window.SCM.isManager ? data.filter(n => n.status === "menunggu persetujuan")
        : data.filter(n => ["ditugaskan", "berlangsung"].includes(n.status));
      nb.hidden = !todo.length; nb.textContent = todo.length;
      nb.title = window.SCM.isManager ? "menunggu persetujuan" : "tugas yang perlu dikerjakan";
    }
  } catch (e) { /* abaikan */ }
}

/* ---------- Lonceng notifikasi ---------- */
const NOTIF_LABEL = {"kontrak hampir habis": "Kontrak hampir habis", "kontrak kedaluwarsa": "Kontrak kedaluwarsa",
  "tugas negosiasi": "Tugas negosiasi", "hasil negosiasi": "Hasil negosiasi", "info": "Info"};

async function loadBell() {
  let res;
  try { res = await api("GET", "/api/notifications"); } catch (e) { return; }
  const c = $("#bellCount");
  c.hidden = !res.belum_dibaca; c.textContent = res.belum_dibaca > 99 ? "99+" : res.belum_dibaca;
  $("#bellList").innerHTML = res.data.length ? res.data.map(n => {
    const contract = n.type.startsWith("kontrak");
    const act = contract && window.SCM.isManager
      ? `<div class="actions"><button class="btn sm primary" data-bell-neg="${esc(n.ref_id)}" data-bell-id="${n.id}">Buat negosiasi</button>
         <a class="btn sm" href="/contracts?q=${encodeURIComponent(n.ref_id)}">Lihat kontrak</a></div>` : "";
    return `<li class="${n.is_read ? "" : "unread"}" data-bell-item="${n.id}" data-ref="${esc(n.ref_id || "")}">
      <span class="ntype">${esc(NOTIF_LABEL[n.type] || n.type)}</span>${esc(n.message)}<time>${fmtTime(n.created_at)}</time>${act}</li>`;
  }).join("") : `<li class="empty">Tidak ada notifikasi</li>`;
  $$("[data-bell-neg]").forEach(b => b.onclick = async e => {
    e.stopPropagation();
    api("POST", `/api/notifications/${b.dataset.bellId}/read`).catch(() => {});
    toggleBell(false);
    openNegotiationForm({type: "perpanjangan", license_id: b.dataset.bellNeg});
  });
  $$("[data-bell-item]").forEach(li => li.onclick = async e => {
    if (e.target.closest("a")) return;
    try { await api("POST", `/api/notifications/${li.dataset.bellItem}/read`); } catch (err) {}
    const ref = li.dataset.ref;
    if (ref.startsWith("NEG-")) location.href = "/negotiations?id=" + encodeURIComponent(ref);
    else loadBell();
  });
}

function toggleBell(show) {
  const m = $("#bellMenu");
  m.hidden = show === undefined ? !m.hidden : !show;
  $("#bellBtn").setAttribute("aria-expanded", String(!m.hidden));
  if (!m.hidden) loadBell();
}

function initBell() {
  if (!$("#bellBtn")) return;
  $("#bellBtn").onclick = e => { e.stopPropagation(); toggleBell(); };
  $("#bellMenu").onclick = e => e.stopPropagation();
  document.addEventListener("click", () => { if (!$("#bellMenu").hidden) toggleBell(false); });
  $("#bellReadAll").onclick = async e => {
    e.preventDefault();
    try { await api("POST", "/api/notifications/read-all"); } catch (err) {}
    loadBell();
  };
  loadBell();
  setInterval(loadBell, 30000);
}

/* ---------- Form "Buat negosiasi" (dipakai lonceng, Dashboard, Kontrak, Negosiasi) ---------- */
function showField(name, show) {
  const f = $(`#modalBody [data-field="${name}"]`);
  if (f) f.classList.toggle("hide", !show);
}

async function openNegotiationForm(preset = {}) {
  if (!window.SCM.isManager) { toast("Hanya Manager yang dapat membuat negosiasi", "error"); return; }
  let lics = [], sups = [], songList = [], emps = [], empErr = "";
  try {
    [lics, sups, songList] = await Promise.all([
      api("GET", "/api/licenses").then(r => r.data), supplierOptions(), api("GET", "/api/songs").then(r => r.data)]);
  } catch (e) { toast(e.message, "error"); return; }
  const byHrm = !!window.SCM.hrmAssign;   // pengerja dipilih HRM (POST /v1/tugas), bukan oleh Manager
  if (!byHrm) { try { emps = (await api("GET", "/api/employees")).data; } catch (e) { empErr = e.message; } }

  const empOpts = [{value: "", label: empErr ? "Daftar pegawai HRM tidak tersedia" : "— Pilih pegawai —"},
    ...emps.filter(e => e.peran_scm !== "manager").map(e => {
      const why = e.cuti ? "cuti" : !e.punya_akun ? "belum punya akun SCM" : "";
      return {value: e.id_user || e.id_pegawai, disabled: !e.bisa_ditugaskan,
        label: `${e.id_pegawai} — ${e.nama} (${e.jabatan})${why ? " · " + why : ""}`};
    })];
  const licOpts = lics.map(l => ({value: l.id,
    label: `${l.id} — ${l.supplier_name} · ${l.status} · berakhir ${fmtDate(l.end_date)}`}));
  const songOptsFor = sup => [{value: "", label: "Semua lagu milik pemasok (blanket)"},
    ...songList.filter(s => s.supplier_id === sup).map(s => ({value: s.id, label: `${s.id} — ${s.title}`}))];
  const due = new Date(); due.setDate(due.getDate() + 7);
  const lic = lics.find(l => l.id === preset.license_id);
  const values = {type: preset.type || "perpanjangan", license_id: preset.license_id || licOpts[0]?.value,
    supplier_id: preset.supplier_id || lic?.supplier_id || sups[0]?.value, song_id: preset.song_id || "",
    due_date: ymd(due)};

  openForm({title: "Buat negosiasi kontrak", submitText: "Tugaskan",
    message: byHrm ? `<span class="hint">Pegawai dipilih otomatis oleh <b>HRM</b>: karyawan divisi LIS yang aktif dengan tugas paling sedikit (manager dan pegawai cuti tidak dipilih). Negosiasi lalu ditugaskan ke akun SCM karyawan tersebut.</span>`
      : empErr ? `<div class="notice warnbox" style="margin:0 0 8px">⚠ ${esc(empErr)}. Status cuti pegawai tidak dapat diperiksa.</div>`
      : `<span class="hint">Pegawai berstatus <b>cuti</b> di HRM tidak dapat dipilih.</span>`,
    fields: [
      {name: "type", label: "Jenis negosiasi", type: "select", required: true, full: true,
        options: [{value: "perpanjangan", label: "Perpanjangan kontrak lama"}, {value: "pembelian baru", label: "Pembelian lisensi baru"}]},
      {name: "license_id", label: "Kontrak yang diperpanjang", type: "select", required: true, full: true, options: licOpts},
      {name: "supplier_id", label: "Pemasok", type: "select", required: true, full: true, options: sups},
      {name: "song_id", label: "Cakupan lagu", type: "select", full: true, options: songOptsFor(values.supplier_id)},
      ...(byHrm ? [] : [{name: "assigned_to", label: "Ditugaskan ke pegawai", type: "select", required: true, full: true, options: empOpts}]),
      {name: "due_date", label: "Tenggat", type: "date", required: true},
    ],
    values,
    onSubmit: async d => {
      const body = {type: d.type, due_date: d.due_date};
      if (!byHrm) body.assigned_to = d.assigned_to;
      if (d.type === "perpanjangan") body.license_id = d.license_id;
      else { body.supplier_id = d.supplier_id; if (d.song_id) body.song_id = d.song_id; }
      const r = await api("POST", "/api/negotiations", body);
      toast(r.pesan);
      loadBell(); loadBadge();
      if (typeof window.onNegotiationChanged === "function") window.onNegotiationChanged(r.data);
    }});
  const typeSel = $('#modalBody [name="type"]'), supSel = $('#modalBody [name="supplier_id"]');
  const sync = () => {
    const renew = typeSel.value === "perpanjangan";
    showField("license_id", renew); showField("supplier_id", !renew); showField("song_id", !renew);
  };
  typeSel.onchange = sync;
  supSel.onchange = () => {
    $('#modalBody [name="song_id"]').innerHTML = songOptsFor(supSel.value)
      .map(o => `<option value="${esc(o.value)}">${esc(o.label)}</option>`).join("");
  };
  sync();
}

/* ---------- Unduh PDF tagihan dari Keuangan ---------- */
// Status tagihan yang sudah ada di Keuangan (PDF tersedia: voucher utang / bukti pembayaran)
const PDF_STATUSES = ["diajukan", "diproses", "dibayar"];
const PDF_TITLE = "PDF dari Keuangan: voucher utang (belum dibayar) atau bukti pembayaran (sudah dibayar)";

async function downloadPdf(url, filename, btn) {
  if (btn) btn.classList.add("loading");
  try {
    const r = await fetch(url, {credentials: "same-origin"});
    if (!r.ok) {
      let msg = `Gagal mengunduh PDF (HTTP ${r.status})`;
      try { const j = await r.json(); msg = j.pesan || j.error || msg; } catch (_) {}
      toast(msg, "error");
      return;
    }
    const href = URL.createObjectURL(await r.blob());
    const link = document.createElement("a");
    link.href = href;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.parentNode.removeChild(link);
    setTimeout(() => URL.revokeObjectURL(href), 10000);
  } catch (e) {
    toast(e.message, "error");
  } finally {
    if (btn) btn.classList.remove("loading");
  }
}

// Baris "Dokumen Keuangan" untuk modal rincian (royalti / pembelian lisensi)
function pdfDetailRow(url, status) {
  if (!PDF_STATUSES.includes(status)) return "";
  const kind = status === "dibayar" ? "Bukti pembayaran" : "Voucher utang";
  return `<tr><td>Dokumen Keuangan</td><td>${esc(kind)} ·
    <button type="button" class="btn sm" id="pdfDetailBtn">Unduh PDF</button>
    <a class="btn sm" href="${esc(url)}?lihat=1" target="_blank" rel="noopener">Buka di browser</a></td></tr>`;
}

function bindPdfDetail(url, filename) {
  const b = $("#pdfDetailBtn");
  if (b) b.onclick = () => downloadPdf(url, filename, b);
}

/* ---------- Opsi pemasok untuk select ---------- */
async function supplierOptions(includeAll = false) {
  const {data} = await api("GET", "/api/suppliers");
  const opts = data.map(s => ({value: s.id, label: `${s.id} — ${s.name}${s.status !== "aktif" ? " (nonaktif)" : ""}`}));
  return includeAll ? [{value: "", label: "Semua pemasok"}, ...opts] : opts;
}

const COUNTRIES = [["ID", "Indonesia"], ["MY", "Malaysia"], ["SG", "Singapura"], ["TH", "Thailand"], ["PH", "Filipina"],
  ["VN", "Vietnam"], ["US", "Amerika Serikat"], ["JP", "Jepang"], ["AU", "Australia"]];
const countryOptions = () => COUNTRIES.map(([v, l]) => ({value: v, label: `${v} — ${l}`}));

function debounce(fn, ms = 300) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }
