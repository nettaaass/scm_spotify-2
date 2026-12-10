"""
routes/integrations.py — Endpoint REST /v1 untuk sistem lain (CRM, Keuangan).
Semua endpoint (kecuali /v1/health) wajib token, salah satu dari:
    Authorization: Bearer <access_token dari POST /oauth/token>
    Authorization: Bearer <SCM_API_TOKEN>   atau   X-API-Key: <SCM_API_TOKEN>
Disarankan sistem pemanggil mengirim header  X-Client-System: CRM | Keuangan | HRM
agar tercatat rapi di Log API (tanpa header ini, nama client OAuth yang dipakai).
"""
from datetime import datetime

from flask import Blueprint, current_app, g, request

from database.db import get_db, reset_demo
from routes.common import (client_label, current_user, err, external_or_manager, get_json, ok, partner_client,
                           token_required, valid_token)
from routes.songs import list_songs_data
from services import license_service as ls
from services.integration_service import forget_tokens, log_activity, rupiah, submit_license_purchase, submit_royalty
from services.purchase_service import get_purchase
from services.royalty_service import get_royalty, process_recap

bp = Blueprint("integrations", __name__, url_prefix="/v1")


@bp.get("/health")
def health():
    db = get_db()
    db.execute("SELECT 1").fetchone()
    return ok({"sistem": "SCM Spotify", "versi": "1.0", "database": "ok",
               "waktu_server": datetime.now().isoformat(timespec="seconds")}, "SCM server aktif")


# ------------------------------------------------------------------ CRM -> SCM
@bp.get("/konten")
@token_required
def konten():
    """Katalog lagu + status ketersediaan per negara (default ID)."""
    db = get_db()
    country = request.args.get("negara", "ID")
    try:
        data = list_songs_data(db, (request.args.get("q") or "").strip(),
                               (request.args.get("id_pemasok") or "").strip(), country)
    except ValueError as e:
        return err(str(e), 422)
    only = (request.args.get("hanya_tersedia") or "").lower() in ("1", "true", "ya")
    out = []
    for s in data:
        if only and not s["ketersediaan"]["tersedia"]:
            continue
        out.append({
            "id_lagu": s["id"], "judul": s["title"], "artis": s["artist"], "album": s["album"],
            "genre": s["genre"], "durasi_detik": s["duration_sec"], "tahun_rilis": s["release_year"],
            "isrc": s["isrc"], "id_pemasok": s["supplier_id"], "nama_pemasok": s["supplier_name"],
            "tersedia": s["ketersediaan"]["tersedia"], "keterangan": s["ketersediaan"]["alasan"],
        })
    g.log_msg = f"Katalog {len(out)} lagu untuk negara {country.upper()}"
    return ok(out, f"Katalog lagu untuk negara {country.upper()}", negara=country.upper(), total=len(out))


@bp.get("/konten/<song_id>/ketersediaan")
@token_required
def ketersediaan(song_id):
    country = request.args.get("negara", "ID")
    try:
        res = ls.check_availability(get_db(), song_id, country)
    except ValueError as e:
        return err(str(e), 422)
    if not res:
        g.log_msg = f"Lagu {song_id} tidak ditemukan"
        return err(f"Lagu {song_id} tidak ditemukan", 404)
    g.log_msg = f"{song_id} di {res['negara']}: {'tersedia' if res['tersedia'] else 'tidak tersedia'}"
    return ok(res, "Lagu tersedia untuk diputar" if res["tersedia"] else "Lagu tidak tersedia untuk diputar")


@bp.post("/pemutaran/rekap")
@bp.post("/pemutaran", endpoint="rekap_alias")   # alias sesuai dokumen kelompok besar
@token_required
def rekap():
    db = get_db()
    try:
        source = (request.headers.get("X-Client-System", "").strip()[:30]
                  or client_label(partner_client()) or "CRM")
        period, accepted, rejected = process_recap(db, get_json(), source)
    except ValueError as e:
        g.log_msg = f"Rekap ditolak: {e}"
        return err(str(e), 422)
    total = rupiah(sum(a["total_royalti"] for a in accepted))
    g.log_msg = f"Rekap {period}: {len(accepted)} diterima, {len(rejected)} ditolak, royalti Rp{total:,.0f}".replace(",", ".")
    data = {"periode": period, "diterima": accepted, "ditolak": rejected,
            "jumlah_diterima": len(accepted), "jumlah_ditolak": len(rejected), "total_royalti": total}
    if accepted:
        log_activity(db, "royalti", f"Rekap pemutaran {period} diterima dari {source}: "
                                    f"{len(accepted)} item, royalti Rp{total:,.0f}".replace(",", "."))
        return ok(data, "Rekap pemutaran diterima dan royalti dihitung", 201)
    if rejected and all(r["kode"] == "DUPLIKAT" for r in rejected):
        return err("Seluruh item rekap sudah pernah diterima (duplikat)", 409, data)
    return err("Seluruh item rekap ditolak", 422, data)


# ------------------------------------------------------------------ Keuangan <-> SCM
@bp.get("/pemasok/<sid>")
@token_required
def pemasok(sid):
    s = get_db().execute("SELECT * FROM suppliers WHERE id=?", (sid,)).fetchone()
    if not s:
        g.log_msg = f"Pemasok {sid} tidak ditemukan"
        return err(f"Pemasok {sid} tidak ditemukan", 404)
    g.log_msg = f"Data pemasok {sid} dikirim"
    return ok({
        "id_pemasok": s["id"], "nama": s["name"], "alamat": s["address"], "email": s["contact_email"],
        "status": s["status"],
        "rekening": {"bank": s["bank_name"], "nomor_rekening": s["account_number"],
                     "atas_nama": s["account_holder"]},
    })


@bp.get("/royalti/<rid>")
@token_required
def royalti_detail(rid):
    r = get_royalty(get_db(), rid)
    if not r:
        return err(f"Royalti {rid} tidak ditemukan", 404)
    g.log_msg = f"Detail royalti {rid}"
    return ok({
        "id_royalti": r["id"], "periode": r["period"], "id_pemasok": r["supplier_id"],
        "nama_pemasok": r["supplier_name"], "id_lagu": r["song_id"], "judul_lagu": r["song_title"],
        "negara": r["country"], "id_kontrak": r["license_id"], "jumlah_pemutaran": r["play_count"],
        "tarif_per_pemutaran": rupiah(r["rate"]), "total_royalti": rupiah(r["amount"]), "mata_uang": "IDR",
        "status_pembayaran": r["payment_status"], "referensi_keuangan": r["finance_ref"],
        "referensi_pembayaran": r["payment_ref"], "tanggal_bayar": r["paid_at"],
    })


STATUS_MAP = {
    "dibayar": "dibayar", "lunas": "dibayar", "paid": "dibayar", "sukses": "dibayar",
    "diproses": "diproses", "proses": "diproses", "processing": "diproses", "pending": "diproses",
    "ditolak": "ditolak", "rejected": "ditolak", "gagal": "ditolak", "failed": "ditolak",
}


def _apply_finance_status(table, label, getter, rec_id, activity_category):
    """Aturan status pembayaran dari Keuangan (dipakai royalti & pembelian lisensi).
    Return (record_lama, record_baru) atau Response error."""
    db = get_db()
    r = getter(db, rec_id)
    if not r:
        g.log_msg = f"{label} {rec_id} tidak ditemukan"
        return err(f"{label} {rec_id} tidak ditemukan", 404)
    try:
        body = get_json()
    except ValueError as e:
        return err(str(e), 422)
    raw = str(body.get("status") or body.get("status_pembayaran") or "").strip().lower()
    new = STATUS_MAP.get(raw)
    if not new:
        g.log_msg = f"Status '{raw}' tidak dikenal"
        return err("Field 'status' wajib salah satu dari: diproses, dibayar, ditolak", 422)
    if r["payment_status"] == "belum diajukan":
        return err(f"{label} {rec_id} belum diajukan ke Keuangan", 409)
    if r["payment_status"] == "dibayar" and new != "dibayar":
        return err(f"{label} {rec_id} sudah berstatus dibayar dan tidak dapat diubah", 409)
    pay_ref = body.get("referensi_pembayaran") or body.get("id_pembayaran") or body.get("payment_ref")
    paid_at = body.get("tanggal_bayar") or body.get("paid_at")
    if new == "dibayar" and not paid_at:
        paid_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    note = body.get("catatan") or body.get("keterangan")
    db.execute(f"""UPDATE {table} SET payment_status=?, payment_ref=COALESCE(?, payment_ref),
                  paid_at=CASE WHEN ?='dibayar' THEN ? ELSE paid_at END, notes=COALESCE(?, notes),
                  updated_at=datetime('now','localtime') WHERE id=?""",
               (new, pay_ref, new, paid_at, note, rec_id))
    db.commit()
    g.log_msg = f"Status {label.lower()} {rec_id}: {r['payment_status']} -> {new}"
    log_activity(db, activity_category, f"Keuangan memperbarui status {label.lower()} {rec_id} menjadi '{new}'")
    return getter(db, rec_id)


@bp.put("/royalti/<rid>/status")
@token_required
def royalti_status(rid):
    r = _apply_finance_status("royalties", "Royalti", get_royalty, rid, "royalti")
    if not isinstance(r, dict):
        return r
    return ok({"id_royalti": rid, "status_pembayaran": r["payment_status"],
               "referensi_pembayaran": r["payment_ref"], "tanggal_bayar": r["paid_at"]},
              "Status pembayaran royalti diperbarui")


@bp.post("/royalti/<rid>/ajukan")
@token_required
def royalti_ajukan(rid):
    """Memicu SCM mengirim tagihan royalti ke Keuangan (SCM -> Keuangan)."""
    if not external_or_manager():
        return err("Akses ditolak: aksi ini hanya untuk Manager atau sistem lain (token)", 403)
    success, msg, r = submit_royalty(get_db(), rid)
    g.log_msg = msg
    if r is None:
        return err(msg, 404)
    return ok({"id_royalti": rid, "status_pembayaran": r["payment_status"], "referensi_keuangan": r["finance_ref"]},
              msg) if success else err(msg, 502 if r["payment_status"] == "gagal kirim" else 409)


# ------------------------------------------------------------------ Keuangan <-> SCM (pembelian lisensi)
def _purchase_json(p):
    return {
        "id_pembelian": p["id"], "id_negosiasi": p["negotiation_id"], "jenis_negosiasi": p["negotiation_type"],
        "id_pemasok": p["supplier_id"], "nama_pemasok": p["supplier_name"],
        "id_kontrak": p["license_id"], "id_kontrak_lama": p["old_license_id"],
        "tanggal_mulai": p["license_start_date"], "tanggal_berakhir": p["license_end_date"],
        "wilayah": p["license_territories"].split(","), "tarif_royalti": rupiah(p["license_rate"]),
        "nominal": rupiah(p["amount"]), "mata_uang": "IDR",
        "status_pembayaran": p["payment_status"], "referensi_keuangan": p["finance_ref"],
        "referensi_pembayaran": p["payment_ref"], "tanggal_bayar": p["paid_at"],
    }


@bp.get("/pembelian-lisensi/<pid>")
@token_required
def pembelian_detail(pid):
    p = get_purchase(get_db(), pid)
    if not p:
        g.log_msg = f"Pembelian lisensi {pid} tidak ditemukan"
        return err(f"Pembelian lisensi {pid} tidak ditemukan", 404)
    g.log_msg = f"Detail pembelian lisensi {pid}"
    return ok(_purchase_json(p))


@bp.put("/pembelian-lisensi/<pid>/status")
@token_required
def pembelian_status(pid):
    p = _apply_finance_status("license_purchases", "Pembelian lisensi", get_purchase, pid, "pembelian")
    if not isinstance(p, dict):
        return p
    return ok({"id_pembelian": pid, "status_pembayaran": p["payment_status"],
               "referensi_pembayaran": p["payment_ref"], "tanggal_bayar": p["paid_at"]},
              "Status pembayaran pembelian lisensi diperbarui")


@bp.post("/pembelian-lisensi/<pid>/ajukan")
@token_required
def pembelian_ajukan(pid):
    """Memicu SCM mengirim tagihan pembelian lisensi ke Keuangan (SCM -> Keuangan)."""
    if not external_or_manager():
        return err("Akses ditolak: aksi ini hanya untuk Manager atau sistem lain (token)", 403)
    success, msg, p = submit_license_purchase(get_db(), pid)
    g.log_msg = msg
    if p is None:
        return err(msg, 404)
    return ok({"id_pembelian": pid, "status_pembayaran": p["payment_status"], "referensi_keuangan": p["finance_ref"]},
              msg) if success else err(msg, 502 if p["payment_status"] == "gagal kirim" else 409)


# ------------------------------------------------------------------ demo
@bp.post("/demo/reset")
@token_required
def demo_reset():
    # Boleh: login Manager, SCM_API_TOKEN, atau client 'demo' (skrip demo bersama, sesuai Grand Design).
    # Client crm / hrm / keuangan tidak boleh mereset data SCM.
    u = current_user()
    if not (valid_token() or partner_client() == "demo" or (u and u["role"] == "manager")):
        return err("Akses ditolak: reset data demo hanya untuk Manager atau client 'demo'", 403)
    db = get_db()
    reset_demo(db, current_app.config)
    forget_tokens()                   # token OAuth ke sistem lain diminta ulang
    if current_app.config["MOCK_MODE"]:
        from routes.mock import reset_store
        reset_store()                 # data mock (cuti, tugas, tagihan) ikut kembali kosong
    g.log_msg = "Data demo direset ke kondisi awal"
    return ok(message="Data demo berhasil direset ke kondisi awal (seed)")
