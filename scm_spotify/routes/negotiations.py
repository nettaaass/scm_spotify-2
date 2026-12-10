"""
routes/negotiations.py — Negosiasi kontrak lisensi, daftar pegawai HRM, permintaan lisensi CRM.
Prefix: /api/negotiations, /api/employees, /api/license-demand
"""
from flask import Blueprint, current_app, request

from database.db import get_db
from routes.common import current_user, err, get_json, login_or_token_required, ok, require_role
from services import negotiation_service as ns
from services.integration_service import fetch_employees, fetch_license_demand

bp = Blueprint("negotiations", __name__, url_prefix="/api")


def _fail(e):
    return err(str(e), e.code, e.detail)


@bp.get("/negotiations")
@login_or_token_required
def list_negotiations():
    a = request.args
    data = ns.list_negotiations(get_db(), current_user(), (a.get("status") or "").strip() or None,
                                (a.get("type") or "").strip() or None, (a.get("assigned_to") or "").strip() or None)
    return ok(data, total=len(data))


@bp.post("/negotiations")
@require_role("manager")
def create_negotiation():
    db = get_db()
    try:
        neg = ns.create(db, current_user(), get_json())
    except ValueError as e:
        return err(str(e), 422)
    except ns.NegotiationError as e:
        return _fail(e)
    return ok(neg, f"Negosiasi {neg['id']} dibuat dan ditugaskan ke {neg['assigned_to_name']}", 201)


@bp.get("/negotiations/<nid>")
@login_or_token_required
def get_negotiation(nid):
    db = get_db()
    neg = ns.get_negotiation(db, nid)
    if not neg:
        return err(f"Negosiasi {nid} tidak ditemukan", 404)
    if not ns.can_view(current_user(), neg):
        return err("Akses ditolak: negosiasi ini bukan tugas Anda", 403)
    return ok(ns.detail(db, neg))


@bp.post("/negotiations/<nid>/start")
@require_role("pegawai")
def start(nid):
    try:
        return ok(ns.start(get_db(), current_user(), nid), f"Negosiasi {nid} dimulai")
    except ns.NegotiationError as e:
        return _fail(e)


@bp.post("/negotiations/<nid>/result")
@require_role("pegawai")
def result(nid):
    try:
        neg = ns.submit_result(get_db(), current_user(), nid, get_json())
    except ValueError as e:
        return err(str(e), 422)
    except ns.NegotiationError as e:
        return _fail(e)
    msg = ("Hasil negosiasi dikirim, menunggu persetujuan Manager" if neg["status"] == "menunggu persetujuan"
           else "Negosiasi dicatat gagal")
    return ok(neg, msg)


@bp.post("/negotiations/<nid>/approve")
@require_role("manager")
def approve(nid):
    try:
        neg = ns.approve(get_db(), current_user(), nid)
    except ns.NegotiationError as e:
        return _fail(e)
    msg = f"Negosiasi {nid} disetujui, kontrak baru {neg['result_license_id']} dibuat"
    if neg.get("purchase_id"):
        msg += f" dan tagihan pembelian lisensi {neg['purchase_id']} disiapkan"
    return ok(neg, msg)


@bp.post("/negotiations/<nid>/reject")
@require_role("manager")
def reject(nid):
    body = request.get_json(silent=True) or {}
    try:
        neg = ns.reject(get_db(), current_user(), nid, body.get("alasan") or body.get("result_notes"))
    except ns.NegotiationError as e:
        return _fail(e)
    return ok(neg, f"Hasil negosiasi {nid} ditolak, status kembali berlangsung")


@bp.post("/negotiations/<nid>/cancel")
@require_role("manager")
def cancel(nid):
    body = request.get_json(silent=True) or {}
    try:
        neg = ns.cancel(get_db(), current_user(), nid, body.get("alasan"))
    except ns.NegotiationError as e:
        return _fail(e)
    return ok(neg, f"Negosiasi {nid} dibatalkan")


# ----------------------------------------------------------------- HRM & CRM (proxy)
@bp.get("/employees")
@require_role("manager")
def employees():
    db = get_db()
    success, items, error = fetch_employees(db)
    if not success:
        return err(f"Daftar pegawai tidak dapat diambil dari HRM: {error}", 502)
    users = {r["hrm_employee_id"]: dict(r) for r in db.execute(
        "SELECT id, username, full_name, role, active, hrm_employee_id FROM users WHERE hrm_employee_id IS NOT NULL")}
    out = []
    for e in items:
        u = users.get(e["id_pegawai"])
        out.append({**e,
                    "cuti": e["status"] == "cuti",
                    "id_user": u["id"] if u else None,
                    "username": u["username"] if u else None,
                    "peran_scm": u["role"] if u else None,
                    "punya_akun": bool(u and u["active"]),
                    "bisa_ditugaskan": bool(u and u["active"] and u["role"] == "pegawai" and e["status"] != "cuti")})
    return ok(out, total=len(out), jumlah_cuti=sum(1 for e in out if e["cuti"]))


@bp.get("/license-demand")
@require_role("manager")
def license_demand():
    if not current_app.config["CRM_DEMAND_PATH"]:
        return ok([], "Data permintaan lisensi CRM tidak diaktifkan", total=0, aktif=False)
    success, items, _error = fetch_license_demand(get_db())
    if not success:
        return ok([], "data CRM belum tersedia", total=0)
    items.sort(key=lambda d: d["jumlah_permintaan"], reverse=True)
    return ok(items, total=len(items))
