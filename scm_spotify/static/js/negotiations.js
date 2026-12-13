/* negotiations.js — Halaman Negosiasi (Manager: buat/setujui/tolak/batalkan; Pegawai: mulai/kirim hasil) */
"use strict";

let cache = [];
const MGR = window.SCM.isManager;
const ACTIVE = ["ditugaskan", "berlangsung"];
const cap = s => s ? s.charAt(0).toUpperCase() + s.slice(1) : "";

function proposalText(n) {
  if (!n.proposed_end_date) return `<span class="hint">Belum ada usulan</span>`;
  return `${fmtDate(n.proposed_start_date)} – ${fmtDate(n.proposed_end_date)}
    <span class="sub">${esc(n.proposed_territories)} · ${fmtRp(n.proposed_rate)}/putar · biaya ${fmtRp(n.license_fee)}</span>`;
}

function actions(n) {
  const b = [`<button class="btn sm" data-detail="${esc(n.id)}">Detail</button>`];
  if (MGR) {
    if (n.status === "menunggu persetujuan")
      b.unshift(`<button class="btn sm primary" data-approve="${esc(n.id)}">Setujui</button>`,
        `<button class="btn sm danger" data-reject="${esc(n.id)}">Tolak</button>`);
    if (ACTIVE.includes(n.status)) b.push(`<button class="btn sm danger" data-cancel="${esc(n.id)}">Batalkan</button>`);
  } else if (n.assigned_to === window.SCM.userId) {
    if (n.status === "ditugaskan") b.unshift(`<button class="btn sm primary" data-start="${esc(n.id)}">Mulai</button>`);
    if (n.status === "berlangsung") b.unshift(`<button class="btn sm primary" data-result="${esc(n.id)}">Kirim hasil</button>`);
  }
  return b.join("");
}

async function load() {
  const p = new URLSearchParams({status: $("#fStatus").value, type: $("#fType").value});
  if ($("#fStaff")) p.set("assigned_to", $("#fStaff").value);
  let all;
  try {
    [cache, all] = await Promise.all([api("GET", "/api/negotiations?" + p).then(r => r.data),
      api("GET", "/api/negotiations").then(r => r.data)]);
  } catch (e) { toast(e.message, "error"); return; }
  const c = st => all.filter(n => st.includes(n.status)).length;
  $("#nAct").textContent = c(ACTIVE);
  $("#nWait").textContent = c(["menunggu persetujuan"]);
  $("#nOk").textContent = c(["berhasil"]);
  $("#nFail").textContent = c(["gagal", "dibatalkan"]);

  const staffSel = $("#fStaff");
  if (staffSel && staffSel.options.length <= 1) {
    const staff = [...new Map(all.map(n => [n.assigned_to, n.assigned_to_name])).entries()];
    staffSel.innerHTML += staff.map(([id, name]) => `<option value="${esc(id)}">${esc(name)}</option>`).join("");
  }

  renderBoard();

  const act = (sel, fn) => $$(sel).forEach(b => b.onclick = () => fn(b));
  act("[data-detail]", b => detail(b.dataset.detail));
  act("[data-start]", async b => { try { await run(b, () => api("POST", `/api/negotiations/${b.dataset.start}/start`)); } catch (e) {} refresh(); });
  act("[data-result]", b => resultForm(b.dataset.result));
  act("[data-approve]", b => approve(b.dataset.approve));
  act("[data-reject]", b => reasonForm(b.dataset.reject, "reject"));
  act("[data-cancel]", b => reasonForm(b.dataset.cancel, "cancel"));
}

// Kolom kanban per status; "Selesai" menggabungkan berhasil, gagal, dibatalkan
const LANES = [["ditugaskan", ["ditugaskan"]], ["berlangsung", ["berlangsung"]],
  ["menunggu persetujuan", ["menunggu persetujuan"]], ["selesai", ["berhasil", "gagal", "dibatalkan"]]];

function negCard(n, today) {
  const late = ACTIVE.includes(n.status) && n.due_date < today;
  const scope = n.song_id ? `${n.song_id} ${n.song_title || ""}` : "semua lagu";
  return `<article class="ncard">
    <div class="top">${idTag(n.id)}${pill(n.status)}</div>
    <div><div class="kind">${esc(cap(n.type))}${n.license_id ? ` · <span class="mono">${esc(n.license_id)}</span>` : ""}</div>
      <h3>${esc(n.supplier_name)}</h3><span class="sub">${esc(scope)}</span></div>
    <div class="meta">
      <span>${icon("user-round")}${esc(n.assigned_to_name)}${n.assigned_to_employee_id ? ` · <span class="mono">${esc(n.assigned_to_employee_id)}</span>` : ""}</span>
      <span class="${late ? "late" : ""}">${icon("clock")}Tenggat ${fmtDate(n.due_date)}${late ? " · lewat tenggat" : ""}</span>
      ${n.result_license_id ? `<span>${icon("file-check-2")}Kontrak baru <span class="mono">${esc(n.result_license_id)}</span></span>` : ""}
      ${n.purchase_id ? `<span>${icon("shopping-bag")}<span class="mono">${esc(n.purchase_id)}</span> · ${esc(n.purchase_status)}</span>` : ""}
    </div>
    ${n.proposed_end_date ? `<div class="prop">${proposalText(n)}</div>` : ""}
    <div class="actions">${actions(n)}</div>
  </article>`;
}

function renderBoard() {
  const today = ymd(new Date());
  if (!cache.length) {
    const filtered = $("#fStatus").value || $("#fType").value || ($("#fStaff") && $("#fStaff").value);
    $("#board").innerHTML = `<div class="emptystate big" style="grid-column:1/-1">${icon(filtered ? "search-x" : "handshake")}
      <p>${filtered ? "Tidak ada negosiasi yang cocok dengan filter." : MGR ? "Belum ada negosiasi." : "Belum ada tugas negosiasi untuk Anda."}</p>
      ${filtered ? `<button class="btn" data-reset>Hapus filter</button>` : MGR ? `<button class="btn primary" data-new>${icon("plus")}Buat negosiasi</button>` : ""}</div>`;
    $$("[data-reset]").forEach(b => b.onclick = () => { ["#fStatus", "#fType", "#fStaff"].forEach(s => { if ($(s)) $(s).value = ""; }); load(); });
    $$("[data-new]").forEach(b => b.onclick = () => openNegotiationForm());
    return;
  }
  $("#board").innerHTML = LANES.map(([key, sts]) => {
    const items = cache.filter(n => sts.includes(n.status));
    return `<section class="lane" aria-label="${esc(cap(key))}">
      <div class="lanehead">${key === "selesai" ? `<span class="pill neutral">Selesai</span>` : pill(key)}<span class="count">${items.length}</span></div>
      <div class="lanebody">${items.length ? items.map(n => negCard(n, today)).join("") : `<div class="none">Tidak ada</div>`}</div></section>`;
  }).join("");
}

function refresh() { load(); loadBadge(); loadBell(); }
window.onNegotiationChanged = () => refresh();

function licRows(l, label) {
  if (!l) return "";
  return `<tr><td>${label}</td><td><b>${esc(l.id)}</b> ${pill(l.status)}<br>${fmtDate(l.start_date)} – ${fmtDate(l.end_date)}
    · ${esc(l.wilayah.join(", "))} · ${fmtRp(l.royalty_rate)}/putar</td></tr>`;
}

async function detail(id) {
  let n;
  try { n = (await api("GET", "/api/negotiations/" + id)).data; } catch (e) { toast(e.message, "error"); return; }
  const b = n.pembelian_lisensi;
  openForm({title: `Negosiasi ${n.id}`, submitText: "Tutup", onSubmit: async () => {},
    message: `<div class="tablewrap"><table class="kv">
      <tr><td>Jenis</td><td>${esc(cap(n.type))} ${pill(n.status)}</td></tr>
      <tr><td>Label / cakupan</td><td>${esc(n.supplier_id)} — ${esc(n.supplier_name)} · ${n.song_id ? esc(n.song_id + " " + (n.song_title || "")) : "semua lagu"}</td></tr>
      <tr><td>Ditugaskan</td><td>${esc(n.assigned_to_name)} (${esc(n.assigned_to_employee_id || "-")}) oleh ${esc(n.assigned_by_name)}</td></tr>
      ${n.tugas_hrm && n.tugas_hrm.aktif ? `<tr><td>Tugas di HRM</td><td id="hrmTask">${hrmTaskText(n.tugas_hrm)} <span class="sub">memuat status…</span></td></tr>` : ""}
      <tr><td>Tenggat</td><td>${fmtDate(n.due_date)}</td></tr>
      ${licRows(n.kontrak_lama, "Kontrak lama")}
      <tr><td>Usulan hasil</td><td>${proposalText(n)}</td></tr>
      <tr><td>Catatan hasil</td><td>${esc(n.result_notes || "—")}</td></tr>
      ${licRows(n.kontrak_hasil, "Kontrak hasil")}
      ${b ? `<tr><td>Pembelian lisensi</td><td><b>${esc(b.id)}</b> ${fmtRp(b.amount)} ${pill(b.payment_status)} <a href="/purchases">buka</a></td></tr>` : ""}
      <tr><td>Waktu</td><td class="mono">dibuat ${fmtTime(n.created_at)} · mulai ${fmtTime(n.started_at)}<br>dikirim ${fmtTime(n.submitted_at)} · diputuskan ${fmtTime(n.decided_at)}</td></tr>
    </table></div>`});
  if (n.tugas_hrm && n.tugas_hrm.aktif) {
    try {
      showHrmTask(n.id, (await api("GET", `/api/negotiations/${n.id}/hrm-task`)).data);
    } catch (e) { showHrmTask(n.id, n.tugas_hrm); }
  }
}

// Isi sel "Tugas di HRM"; Manager mendapat tombol kirim ulang jika sinkron gagal / belum tercatat
function showHrmTask(nid, t) {
  const cell = $("#hrmTask");
  if (!cell) return;
  const needSync = MGR && (!t.tugas_id || t.error);
  cell.innerHTML = hrmTaskText(t) + (needSync
    ? `<br><button type="button" class="btn sm" id="hrmSyncBtn">Kirim ulang ke HRM</button>` : "");
  const b = $("#hrmSyncBtn");
  if (b) b.onclick = async () => {
    b.classList.add("loading");
    try {
      const r = await api("POST", `/api/negotiations/${nid}/hrm-sync`);
      toast(r.pesan || "Tersinkron dengan HRM");
      let live = r.data;
      try { live = (await api("GET", `/api/negotiations/${nid}/hrm-task`)).data; } catch (_) {}
      showHrmTask(nid, live);
    } catch (e) {
      toast(e.message, "error");
      b.classList.remove("loading");
    }
  };
}

function hrmTaskText(t) {
  if (!t.tugas_id) return t.error ? `<span style="color:var(--red)">Belum tercatat di HRM: ${esc(t.error)}</span>`
                                  : `<span class="sub">Belum tercatat di HRM</span>`;
  let s = `<b>${esc(t.tugas_id)}</b>${t.status ? " " + pill(t.status) : ""} · petugas HRM ${esc(t.nama_karyawan || "")} (${esc(t.karyawan_id || "-")})`;
  if (t.cocok === false) s += `<br><span style="color:var(--amber)">HRM memilih petugas yang berbeda dengan penugasan di SCM.</span>`;
  if (t.error) s += `<br><span class="sub" style="color:var(--red)">Sinkron terakhir gagal: ${esc(t.error)}</span>`;
  if (t.error_status) s += `<br><span class="sub">Status terbaru tidak dapat diambil dari HRM.</span>`;
  return s;
}

async function resultForm(id) {
  let n;
  try { n = (await api("GET", "/api/negotiations/" + id)).data; } catch (e) { toast(e.message, "error"); return; }
  const old = n.kontrak_lama;
  let start = n.proposed_start_date, end = n.proposed_end_date;
  if (!start) {
    const s = old && n.type === "perpanjangan" ? new Date(old.end_date + "T00:00:00") : new Date();
    if (old && n.type === "perpanjangan") s.setDate(s.getDate() + 1);
    start = ymd(s);
  }
  if (!end) { const e = new Date(start + "T00:00:00"); e.setFullYear(e.getFullYear() + 1); e.setDate(e.getDate() - 1); end = ymd(e); }
  openForm({title: `Kirim hasil negosiasi ${n.id}`, submitText: "Kirim hasil",
    message: old ? `<span class="hint">Kontrak lama ${esc(old.id)}: ${fmtDate(old.start_date)} – ${fmtDate(old.end_date)}, ${esc(old.wilayah.join(", "))}, ${fmtRp(old.royalty_rate)}/putar.</span>` : "",
    fields: [
      {name: "hasil", label: "Hasil negosiasi", type: "select", full: true, required: true,
        options: [{value: "sepakat", label: "Sepakat — ajukan ke Manager"}, {value: "gagal", label: "Gagal — label tidak sepakat"}]},
      {name: "proposed_start_date", label: "Tanggal mulai kontrak baru", type: "date", required: true},
      {name: "proposed_end_date", label: "Tanggal berakhir kontrak baru", type: "date", required: true},
      {name: "proposed_territories", label: "Wilayah", required: true, placeholder: "ID,MY,SG", help: "ISO 2 huruf dipisah koma, atau WW"},
      {name: "proposed_rate", label: "Tarif royalti per pemutaran (Rp)", type: "number", step: "0.01", min: 0.01, required: true},
      {name: "license_fee", label: "Biaya lisensi (Rp)", type: "number", step: "1", min: 0, full: true,
        help: "Jika > 0, tagihan pembelian lisensi dibuat setelah disetujui Manager"},
      {name: "result_notes", label: "Catatan / alasan", type: "textarea", full: true},
    ],
    values: {hasil: "sepakat", proposed_start_date: start, proposed_end_date: end,
      proposed_territories: n.proposed_territories || old?.territories || "ID", proposed_rate: n.proposed_rate ?? old?.royalty_rate ?? "",
      license_fee: n.license_fee || 0, result_notes: ""},
    onSubmit: async d => {
      const body = d.hasil === "gagal" ? {hasil: "gagal", result_notes: d.result_notes}
        : {...d, proposed_rate: Number(d.proposed_rate), license_fee: Number(d.license_fee || 0)};
      const r = await api("POST", `/api/negotiations/${id}/result`, body); toast(r.pesan); refresh();
    }});
  const sel = $('#modalBody [name="hasil"]');
  const sync = () => ["proposed_start_date", "proposed_end_date", "proposed_territories", "proposed_rate", "license_fee"]
    .forEach(f => showField(f, sel.value === "sepakat"));
  sel.onchange = sync; sync();
}

async function approve(id) {
  const n = cache.find(x => x.id === id);
  if (!await confirmDialog(`Setujui hasil ${id}?`,
    `Kontrak baru akan dibuat: ${fmtDate(n.proposed_start_date)} – ${fmtDate(n.proposed_end_date)}, wilayah ${esc(n.proposed_territories)},
     tarif ${fmtRp(n.proposed_rate)}/putar.${n.license_fee > 0 ? ` Tagihan pembelian lisensi <b>${fmtRp(n.license_fee)}</b> disiapkan untuk diajukan ke Keuangan.` : ""}
     ${n.license_id ? `Kontrak lama ${esc(n.license_id)} tidak diubah.` : ""}`, "Setujui")) return;
  try { await run(null, () => api("POST", `/api/negotiations/${id}/approve`)); } catch (e) {}
  refresh();
}

function reasonForm(id, kind) {
  const reject = kind === "reject";
  openForm({title: reject ? `Tolak hasil ${id}` : `Batalkan negosiasi ${id}`, danger: true,
    submitText: reject ? "Tolak" : "Batalkan negosiasi",
    message: reject ? "Status kembali <b>berlangsung</b> dan pegawai menerima notifikasi alasan penolakan." : "Negosiasi ditutup tanpa kontrak baru.",
    fields: [{name: "alasan", label: "Alasan", type: "textarea", full: true, required: reject}],
    onSubmit: async d => {
      const r = await api("POST", `/api/negotiations/${id}/${kind}`, d); toast(r.pesan); refresh();
    }});
}

async function loadDemand() {
  const tb = $("#tDemand");
  if (!tb) return;
  let res, songs = [];
  try { [res, songs] = await Promise.all([api("GET", "/api/license-demand"), api("GET", "/api/songs").then(r => r.data)]); }
  catch (e) { tb.innerHTML = emptyRow(5, e.message, "cloud-off"); return; }
  const known = new Set(songs.map(s => (s.title + "|" + s.artist).toLowerCase()));
  $("#demandInfo").textContent = res.data.length ? "Bahan pertimbangan pembelian lisensi baru" : res.pesan;
  tb.innerHTML = res.data.length ? res.data.map(d => {
    const inCat = known.has((d.judul + "|" + d.artis).toLowerCase());
    return `<tr><td>${esc(d.judul)}</td><td>${esc(d.artis)}</td><td>${esc(d.negara)}</td><td class="num">${fmtNum(d.jumlah_permintaan)}</td>
      <td>${inCat ? pill("tersedia", "Ada di katalog") : pill("belum diajukan", "Belum ada")}</td></tr>`;
  }).join("") : emptyRow(5, res.pesan || "Data CRM belum tersedia.", "inbox");
}

["#fStatus", "#fType", "#fStaff"].forEach(s => { if ($(s)) $(s).onchange = load; });
if ($("#btnAdd")) $("#btnAdd").onclick = () => openNegotiationForm();

(async () => {
  await load();
  loadDemand();
  const q = new URLSearchParams(location.search);
  if (q.get("id")) detail(q.get("id"));
  else if (q.get("buat") && MGR) openNegotiationForm({type: "perpanjangan", license_id: q.get("buat")});
})();
