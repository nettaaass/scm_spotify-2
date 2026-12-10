"""
routes/license_purchases.py — Tagihan pembelian lisensi ke Keuangan (untuk dashboard).
Prefix: /api/license-purchases
"""
from flask import Blueprint, request

from database.db import get_db, rows
from routes.common import err, finance_pdf, login_or_token_required, ok, require_role
from services.integration_service import SUBMITTABLE, submit_license_purchase
from services.purchase_service import PURCHASE_SELECT, get_purchase, summary

bp = Blueprint("license_purchases", __name__, url_prefix="/api/license-purchases")


@bp.get("")
@login_or_token_required
def list_purchases():
    sql, params = PURCHASE_SELECT + " WHERE 1=1", []
    for key, col in (("status", "b.payment_status"), ("supplier_id", "b.supplier_id")):
        v = (request.args.get(key) or "").strip()
        if v:
            sql += f" AND {col}=?"
            params.append(v)
    db = get_db()
    data = rows(db.execute(sql + " ORDER BY b.created_at DESC, b.id DESC", params))
    return ok(data, total=len(data), ringkasan=summary(db))


@bp.get("/<pid>")
@login_or_token_required
def get_one(pid):
    p = get_purchase(get_db(), pid)
    return ok(p) if p else err(f"Pembelian lisensi {pid} tidak ditemukan", 404)


@bp.get("/<pid>/pdf")
@login_or_token_required
def purchase_pdf(pid):
    """PDF dari Keuangan: GET {KEUANGAN}/v1/pembelian-lisensi/{id}/pdf."""
    return finance_pdf("Pembelian lisensi", get_purchase(get_db(), pid), pid, "KEUANGAN_LICENSE_PATH")


@bp.post("/<pid>/submit")
@require_role("manager")
def submit(pid):
    success, msg, p = submit_license_purchase(get_db(), pid)
    if p is None:
        return err(msg, 404)
    if success:
        return ok(p, msg)
    return err(msg, 502 if p["payment_status"] == "gagal kirim" else 409, p)


@bp.post("/submit-pending")
@require_role("manager")
def submit_pending():
    db = get_db()
    ids = [r["id"] for r in db.execute(
        f"SELECT id FROM license_purchases WHERE payment_status IN ({','.join('?' * len(SUBMITTABLE))}) ORDER BY id",
        SUBMITTABLE)]
    if not ids:
        return err("Tidak ada pembelian lisensi yang perlu diajukan", 409)
    results = []
    for pid in ids:
        success, msg, _ = submit_license_purchase(db, pid)
        results.append({"id_pembelian": pid, "berhasil": success, "pesan": msg})
    n_ok = sum(1 for r in results if r["berhasil"])
    msg = f"{n_ok} dari {len(results)} pembelian lisensi berhasil diajukan ke Keuangan"
    if n_ok == 0:
        return err(msg, 502, results)
    return ok(results, msg)
