"""
routes/licenses.py — CRUD kontrak lisensi + daftar kontrak yang perlu ditindaklanjuti.
Prefix: /api/licenses
Lihat: semua peran. Tambah/ubah/hapus: hanya Manager.
"""
import sqlite3

from flask import Blueprint, request

from database.db import get_db, next_id
from routes.common import err, get_json, login_or_token_required, ok, require_role
from services import license_service as ls
from services.integration_service import log_activity

bp = Blueprint("licenses", __name__, url_prefix="/api")

# negotiation_* = negosiasi terakhir untuk kontrak ini; renewed_by = negosiasi yang menghasilkan kontrak ini
LIC_SELECT = """SELECT l.*, p.name AS supplier_name, s.title AS song_title,
       (SELECT n.id FROM negotiations n WHERE n.license_id=l.id ORDER BY n.created_at DESC, n.id DESC LIMIT 1) AS negotiation_id,
       (SELECT n.status FROM negotiations n WHERE n.license_id=l.id ORDER BY n.created_at DESC, n.id DESC LIMIT 1) AS negotiation_status,
       (SELECT n.id FROM negotiations n WHERE n.result_license_id=l.id LIMIT 1) AS source_negotiation_id
FROM licenses l JOIN suppliers p ON p.id=l.supplier_id LEFT JOIN songs s ON s.id=l.song_id"""


def get_license(db, lid):
    r = db.execute(LIC_SELECT + " WHERE l.id=?", (lid,)).fetchone()
    return ls.enrich_license(r) if r else None


@bp.get("/licenses")
@login_or_token_required
def list_licenses():
    db = get_db()
    ls.refresh_statuses(db)
    sql, params = LIC_SELECT + " WHERE 1=1", []
    for key, col in (("status", "l.status"), ("supplier_id", "l.supplier_id")):
        v = (request.args.get(key) or "").strip()
        if v:
            sql += f" AND {col}=?"
            params.append(v)
    q = (request.args.get("q") or "").strip()
    if q:
        sql += " AND (l.id LIKE ? OR p.name LIKE ? OR l.territories LIKE ?)"
        params += [f"%{q}%"] * 3
    data = [ls.enrich_license(r) for r in db.execute(sql + " ORDER BY date(l.end_date)", params)]
    return ok(data, total=len(data))


@bp.get("/licenses/notifications")
@login_or_token_required
def notifications():
    """Kontrak hampir habis / kedaluwarsa yang belum punya negosiasi aktif atau berhasil."""
    db = get_db()
    ls.refresh_statuses(db)
    data = [ls.enrich_license(r) for r in db.execute(
        LIC_SELECT + f" WHERE l.status IN ('hampir habis','kedaluwarsa') AND {ls.NO_OPEN_NEGOTIATION_SQL} "
                     "ORDER BY CASE l.status WHEN 'hampir habis' THEN 0 ELSE 1 END, date(l.end_date)")]
    return ok(data, total=len(data))


@bp.get("/licenses/<lid>")
@login_or_token_required
def get_one(lid):
    db = get_db()
    ls.refresh_statuses(db)
    d = get_license(db, lid)
    return ok(d) if d else err(f"Kontrak {lid} tidak ditemukan", 404)


@bp.post("/licenses")
@require_role("manager")
def create_license():
    db = get_db()
    try:
        data = ls.validate_license_payload(db, get_json())
    except LookupError as e:
        return err(str(e), 409)
    except ValueError as e:
        return err(str(e), 422)
    lid = next_id(db, "licenses", "LIC-", 3)
    db.execute(f"INSERT INTO licenses (id,{','.join(data)}) VALUES (?{',?' * len(data)})", [lid, *data.values()])
    db.commit()
    log_activity(db, "kontrak", f"Kontrak {lid} ditambahkan (status: {data['status']})")
    return ok(get_license(db, lid), "Kontrak berhasil ditambahkan", 201)


@bp.put("/licenses/<lid>")
@require_role("manager")
def update_license(lid):
    db = get_db()
    existing = db.execute("SELECT * FROM licenses WHERE id=?", (lid,)).fetchone()
    if not existing:
        return err(f"Kontrak {lid} tidak ditemukan", 404)
    existing = dict(existing)
    try:
        body = get_json()
        data = ls.validate_license_payload(db, body, existing)
    except LookupError as e:
        return err(str(e), 409)
    except ValueError as e:
        return err(str(e), 422)
    used = db.execute("SELECT 1 FROM royalties WHERE license_id=?", (lid,)).fetchone()
    if used and (data["supplier_id"] != existing["supplier_id"] or data["song_id"] != existing["song_id"]):
        return err("Pemasok/lagu kontrak tidak dapat diganti karena kontrak sudah dipakai untuk royalti", 409)
    db.execute(f"UPDATE licenses SET {', '.join(k + '=?' for k in data)}, updated_at=datetime('now','localtime') "
               f"WHERE id=?", [*data.values(), lid])
    db.commit()
    log_activity(db, "kontrak", f"Kontrak {lid} diperbarui (status: {data['status']})")
    return ok(get_license(db, lid), "Kontrak berhasil diperbarui")


@bp.delete("/licenses/<lid>")
@require_role("manager")
def delete_license(lid):
    db = get_db()
    if not db.execute("SELECT 1 FROM licenses WHERE id=?", (lid,)).fetchone():
        return err(f"Kontrak {lid} tidak ditemukan", 404)
    try:
        db.execute("DELETE FROM licenses WHERE id=?", (lid,))
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        return err("Kontrak tidak dapat dihapus karena sudah dipakai dalam perhitungan royalti, negosiasi, "
                   "atau pembelian lisensi", 409)
    log_activity(db, "kontrak", f"Kontrak {lid} dihapus")
    return ok(message=f"Kontrak {lid} berhasil dihapus")
