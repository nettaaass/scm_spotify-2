/* logs.js — Halaman Log API */
"use strict";

function statusPill(code) {
  if (code === null || code === undefined) return pill("gagal", "Tidak terhubung");
  return `<span class="pill ${code < 300 ? "ok" : code < 500 ? "warn" : "bad"}">${code}</span>`;
}

async function load() {
  const p = new URLSearchParams({direction: $("#fDir").value, system: $("#fSys").value, errors: $("#fErr").checked ? "1" : ""});
  let data;
  try { data = (await api("GET", "/api/logs?" + p)).data; } catch (e) { toast(e.message, "error"); return; }
  $("#tbody").innerHTML = data.length ? data.map(l => `
    <tr><td class="mono">${esc(l.created_at)}</td>
    <td>${l.direction === "MASUK" ? pill("aktif", "Masuk") : pill("diajukan", "Keluar")}</td>
    <td>${esc(l.sender)}</td><td>${esc(l.receiver)}</td><td class="mono">${esc(l.method)}</td>
    <td class="mono">${esc(l.endpoint)}</td><td>${statusPill(l.status_code)}</td>
    <td>${esc(l.message || "")}</td><td class="num">${l.duration_ms ?? "—"} ms</td></tr>`).join("")
    : `<tr><td colspan="9" class="empty">Belum ada log komunikasi API</td></tr>`;
}

$("#btnRefresh").onclick = async e => { e.target.disabled = true; await load(); e.target.disabled = false; toast("Log diperbarui"); };
$("#btnClear").onclick = async () => {
  if (!await confirmDialog("Bersihkan log API?", "Seluruh riwayat log komunikasi API akan dihapus.")) return;
  try { await run(null, () => api("DELETE", "/api/logs")); load(); } catch (e) {}
};
["#fDir", "#fSys", "#fErr"].forEach(s => $(s).onchange = load);
setInterval(() => { if ($("#auto").checked) load(); }, 5000);
load();
