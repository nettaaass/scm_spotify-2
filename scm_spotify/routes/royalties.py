"""
routes/royalties.py — Data royalti, rekap pemutaran, pengajuan ke Keuangan (untuk dashboard).
Prefix: /api/royalties  dan  /api/playbacks
"""
from flask import Blueprint, request

from database.db import get_db, rows
from routes.common import err, finance_pdf, login_or_token_required, ok, require_role
from services.integration_service import SUBMITTABLE, submit_royalty
from services.royalty_service import ROYALTY_SELECT, get_royalty, summary

bp = Blueprint("royalties", __name__, url_prefix="/api")


@bp.get("/royalties")
@login_or_token_required
def list_royalties():
    sql, params = ROYALTY_SELECT + " WHERE 1=1", []
    for key, col in (("period", "r.period"), ("status", "r.payment_status"), ("supplier_id", "r.supplier_id")):
        v = (request.args.get(key) or "").strip()
        if v:
            sql += f" AND {col}=?"
            params.append(v)
    db = get_db()
    data = rows(db.execute(sql + " ORDER BY r.period DESC, r.id DESC", params))
    periods = [r["period"] for r in db.execute("SELECT DISTINCT period FROM royalties ORDER BY period DESC")]
    return ok(data, total=len(data), ringkasan=summary(db), periode_tersedia=periods)


@bp.get("/royalties/<rid>")
@login_or_token_required
def get_one(rid):
    r = get_royalty(get_db(), rid)
    return ok(r) if r else err(f"Royalti {rid} tidak ditemukan", 404)


@bp.get("/royalties/<rid>/pdf")
@login_or_token_required
def royalty_pdf(rid):
    """PDF dari Keuangan: GET {KEUANGAN}/v1/royalti/{id}/pdf (voucher utang / bukti pembayaran)."""
    return finance_pdf("Royalti", get_royalty(get_db(), rid), rid, "KEUANGAN_ROYALTY_PATH")


@bp.post("/royalties/<rid>/submit")
@require_role("manager")
def submit(rid):
    success, msg, r = submit_royalty(get_db(), rid)
    if r is None:
        return err(msg, 404)
    if success:
        return ok(r, msg)
    return err(msg, 409 if r["payment_status"] not in ("gagal kirim",) else 502, r)


@bp.post("/royalties/submit-pending")
@require_role("manager")
def submit_pending():
    db = get_db()
    ids = [r["id"] for r in db.execute(
        f"SELECT id FROM royalties WHERE payment_status IN ({','.join('?' * len(SUBMITTABLE))}) ORDER BY id",
        SUBMITTABLE)]
    if not ids:
        return err("Tidak ada royalti yang perlu diajukan", 409)
    results = []
    for rid in ids:
        success, msg, _ = submit_royalty(db, rid)
        results.append({"id_royalti": rid, "berhasil": success, "pesan": msg})
    n_ok = sum(1 for r in results if r["berhasil"])
    msg = f"{n_ok} dari {len(results)} royalti berhasil diajukan ke Keuangan"
    if n_ok == 0:
        return err(msg, 502, results)
    return ok(results, msg)


@bp.get("/playbacks")
@login_or_token_required
def playbacks():
    data = rows(get_db().execute(
        """SELECT pr.*, s.title AS song_title, r.id AS royalty_id FROM playback_records pr
           JOIN songs s ON s.id=pr.song_id LEFT JOIN royalties r ON r.playback_id=pr.id
           ORDER BY pr.id DESC LIMIT 500"""))
    return ok(data, total=len(data))
