"""
routes/suppliers.py — CRUD pemasok (dipakai dashboard, juga bisa diuji via Postman dengan token).
Prefix: /api/suppliers
"""
import sqlite3

from flask import Blueprint, request

from database.db import get_db, next_id, one, rows
from routes.common import EMAIL_RE, err, get_json, login_or_token_required, ok, require_role, req_str
from services.integration_service import log_activity

bp = Blueprint("suppliers", __name__, url_prefix="/api/suppliers")

FIELDS = ["name", "address", "bank_name", "account_number", "account_holder", "contact_email", "status"]


def validate(db, data, existing=None):
    src = dict(existing or {})
    src.update({k: v for k, v in data.items() if k in FIELDS})
    clean = {
        "name": req_str(src, "name", "Nama label/distributor", 120),
        "address": req_str(src, "address", "Alamat", 250),
        "bank_name": req_str(src, "bank_name", "Nama bank", 60),
        "account_number": req_str(src, "account_number", "Nomor rekening", 30),
        "account_holder": req_str(src, "account_holder", "Nama pemilik rekening", 120),
        "contact_email": req_str(src, "contact_email", "Email", 120, required=False),
        "status": (str(src.get("status") or "aktif")).strip().lower(),
    }
    if not clean["account_number"].replace("-", "").replace(" ", "").isdigit():
        raise ValueError("Nomor rekening hanya boleh berisi angka")
    clean["account_number"] = clean["account_number"].replace("-", "").replace(" ", "")
    if clean["contact_email"] and not EMAIL_RE.match(clean["contact_email"]):
        raise ValueError("Format email tidak valid")
    if clean["status"] not in ("aktif", "nonaktif"):
        raise ValueError("Status pemasok harus 'aktif' atau 'nonaktif'")
    q, p = "SELECT id FROM suppliers WHERE lower(name)=lower(?)", [clean["name"]]
    if existing:
        q += " AND id<>?"
        p.append(existing["id"])
    dup = db.execute(q, p).fetchone()
    if dup:
        raise LookupError(f"Nama pemasok '{clean['name']}' sudah terdaftar ({dup['id']})")
    return clean


@bp.get("")
@login_or_token_required
def list_suppliers():
    db = get_db()
    q = (request.args.get("q") or "").strip()
    status = (request.args.get("status") or "").strip().lower()
    sql = """SELECT p.*,
               (SELECT COUNT(*) FROM songs s WHERE s.supplier_id=p.id) AS jumlah_lagu,
               (SELECT COUNT(*) FROM licenses l WHERE l.supplier_id=p.id) AS jumlah_kontrak
             FROM suppliers p WHERE 1=1"""
    params = []
    if q:
        sql += " AND (p.name LIKE ? OR p.id LIKE ? OR p.address LIKE ?)"
        params += [f"%{q}%"] * 3
    if status:
        sql += " AND p.status=?"
        params.append(status)
    return ok(rows(db.execute(sql + " ORDER BY p.id", params)))


@bp.get("/<sid>")
@login_or_token_required
def get_supplier(sid):
    s = one(get_db().execute("SELECT * FROM suppliers WHERE id=?", (sid,)).fetchone())
    return ok(s) if s else err(f"Pemasok {sid} tidak ditemukan", 404)


@bp.post("")
@require_role("manager")
def create_supplier():
    db = get_db()
    try:
        data = validate(db, get_json())
    except LookupError as e:
        return err(str(e), 409)
    except ValueError as e:
        return err(str(e), 422)
    sid = next_id(db, "suppliers", "LBL-", 3)
    db.execute(f"INSERT INTO suppliers (id,{','.join(data)}) VALUES (?{',?' * len(data)})",
               [sid, *data.values()])
    db.commit()
    log_activity(db, "pemasok", f"Pemasok {sid} - {data['name']} ditambahkan")
    return ok(one(db.execute("SELECT * FROM suppliers WHERE id=?", (sid,)).fetchone()),
              "Pemasok berhasil ditambahkan", 201)


@bp.put("/<sid>")
@require_role("manager")
def update_supplier(sid):
    db = get_db()
    existing = one(db.execute("SELECT * FROM suppliers WHERE id=?", (sid,)).fetchone())
    if not existing:
        return err(f"Pemasok {sid} tidak ditemukan", 404)
    try:
        data = validate(db, get_json(), existing)
    except LookupError as e:
        return err(str(e), 409)
    except ValueError as e:
        return err(str(e), 422)
    db.execute(f"UPDATE suppliers SET {', '.join(k + '=?' for k in data)}, "
               f"updated_at=datetime('now','localtime') WHERE id=?", [*data.values(), sid])
    db.commit()
    log_activity(db, "pemasok", f"Pemasok {sid} diperbarui")
    return ok(one(db.execute("SELECT * FROM suppliers WHERE id=?", (sid,)).fetchone()), "Pemasok berhasil diperbarui")


@bp.delete("/<sid>")
@require_role("manager")
def delete_supplier(sid):
    db = get_db()
    if not db.execute("SELECT 1 FROM suppliers WHERE id=?", (sid,)).fetchone():
        return err(f"Pemasok {sid} tidak ditemukan", 404)
    try:
        db.execute("DELETE FROM suppliers WHERE id=?", (sid,))
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        return err("Pemasok tidak dapat dihapus karena masih memiliki lagu, kontrak, atau royalti. "
                   "Ubah status menjadi 'nonaktif' sebagai gantinya.", 409)
    log_activity(db, "pemasok", f"Pemasok {sid} dihapus")
    return ok(message=f"Pemasok {sid} berhasil dihapus")
