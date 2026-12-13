/* logs.js — Halaman Log API */
"use strict";

const isErr = l => l.status_code === null || l.status_code === undefined || l.status_code >= 400;

function statusCode(code) {
  if (code === null || code === undefined) return `<span class="code bad" title="Tidak terhubung">ERR</span>`;
  return `<span class="code ${code < 300 ? "ok" : code < 500 ? "warn" : "bad"}">${code}</span>`;
}

async function load() {
  const p = new URLSearchParams({direction: $("#fDir").value, system: $("#fSys").value, errors: $("#fErr").checked ? "1" : ""});
  let data;
  try { data = (await api("GET", "/api/logs?" + p)).data; } catch (e) { toast(e.message, "error"); return; }

  const durs = data.map(l => l.duration_ms).filter(v => v !== null && v !== undefined);
  const inbound = data.filter(l => l.direction === "MASUK").length;
  $("#lTotal").textContent = fmtNum(data.length);
  $("#lDir").textContent = `${fmtNum(inbound)} masuk · ${fmtNum(data.length - inbound)} keluar`;
  $("#lErr").textContent = fmtNum(data.filter(isErr).length);
  $("#lAvg").textContent = durs.length ? `${fmtNum(Math.round(durs.reduce((a, b) => a + b, 0) / durs.length))} ms` : "–";
  $("#lMax").textContent = durs.length ? `Terlama ${fmtNum(Math.max(...durs))} ms` : "Belum ada data durasi";

  const filtered = $("#fDir").value || $("#fSys").value || $("#fErr").checked;
  $("#tbody").innerHTML = data.length ? data.map(l => {
    const inb = l.direction === "MASUK";
    return `<tr>
    <td class="mono" style="white-space:nowrap">${esc(l.created_at)}</td>
    <td><span class="dir ${inb ? "in" : "out"}">${icon(inb ? "arrow-down-left" : "arrow-up-right")}${inb ? "Masuk" : "Keluar"}</span></td>
    <td style="white-space:nowrap"><b>${esc(l.sender)}</b><span class="sub">ke ${esc(l.receiver)}</span></td>
    <td><span class="method ${esc(String(l.method).toLowerCase())}">${esc(l.method)}</span></td>
    <td class="mono" style="max-width:320px;overflow-wrap:anywhere">${esc(l.endpoint)}</td>
    <td>${statusCode(l.status_code)}</td>
    <td style="min-width:200px">${esc(l.message || "")}</td>
    <td class="num"><span class="mono ${l.duration_ms >= 1000 ? "slow" : ""}">${l.duration_ms ?? "–"} ms</span></td></tr>`;
  }).join("") : filtered
    ? emptyRow(8, "Tidak ada log yang cocok dengan filter.", "search-x", `<button class="btn" data-reset>Hapus filter</button>`)
    : emptyRow(8, "Belum ada log komunikasi API.", "activity", `<button class="btn" data-refresh>${icon("refresh-cw")}Muat ulang</button>`);
  $$("[data-reset]").forEach(b => b.onclick = () => { $("#fDir").value = ""; $("#fSys").value = ""; $("#fErr").checked = false; load(); });
  $$("[data-refresh]").forEach(b => b.onclick = load);
}

$("#btnRefresh").onclick = async e => { const b = e.currentTarget; b.disabled = true; await load(); b.disabled = false; toast("Log diperbarui"); };
$("#btnClear").onclick = async () => {
  if (!await confirmDialog("Bersihkan log API?", "Seluruh riwayat log komunikasi API akan dihapus.")) return;
  try { await run(null, () => api("DELETE", "/api/logs")); load(); } catch (e) {}
};
["#fDir", "#fSys", "#fErr"].forEach(s => $(s).onchange = load);
setInterval(() => { if ($("#auto").checked) load(); }, 5000);
load();
