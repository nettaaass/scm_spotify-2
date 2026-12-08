"""
routes/songs.py — CRUD katalog lagu + pencarian/filter + cek ketersediaan.
Prefix: /api/songs
"""
import sqlite3

from flask import Blueprint, request

from database.db import get_db, next_id, one
from routes.common import err, get_json, login_or_token_required, ok, require_role, opt_int, req_str
from services import license_service as ls
from services.integration_service import log_activity

bp = Blueprint("songs", __name__, url_prefix="/api/songs")

FIELDS = ["title", "artist", "supplier_id", "album", "genre", "duration_sec", "release_year", "isrc"]

SONG_SELECT = """SELECT s.*, p.name AS supplier_name, p.status AS supplier_status
                 FROM songs s JOIN suppliers p ON p.id = s.supplier_id"""


def validate(db, data, existing=None):
    src = dict(existing or {})
    src.update({k: v for k, v in data.items() if k in FIELDS})
    clean = {
        "title": req_str(src, "title", "Judul lagu", 150),
        "artist": req_str(src, "artist", "Nama artis", 150),
        "supplier_id": req_str(src, "supplier_id", "Pemasok", 20),
        "album": req_str(src, "album", "Album", 150, required=False),
        "genre": req_str(src, "genre", "Genre", 50, required=False),
        "duration_sec": opt_int(src, "duration_sec", "Durasi (detik)", 1, 7200),
        "release_year": opt_int(src, "release_year", "Tahun rilis", 1900, 2100),
        "isrc": (req_str(src, "isrc", "ISRC", 15, required=False) or None),
    }
    if clean["isrc"]:
        clean["isrc"] = clean["isrc"].upper().replace("-", "")
        if not (len(clean["isrc"]) == 12 and clean["isrc"].isalnum()):
            raise ValueError("ISRC harus 12 karakter huruf/angka, contoh IDNR02400001")
    if not db.execute("SELECT 1 FROM suppliers WHERE id=?", (clean["supplier_id"],)).fetchone():
        raise ValueError(f"Pemasok {clean['supplier_id']} tidak ditemukan")
    ex_id = existing["id"] if existing else ""
    dup = db.execute("SELECT id FROM songs WHERE lower(title)=lower(?) AND lower(artist)=lower(?) AND id<>?",
                     (clean["title"], clean["artist"], ex_id)).fetchone()
    if dup:
        raise LookupError(f"Lagu '{clean['title']}' oleh {clean['artist']} sudah ada ({dup['id']})")
    if clean["isrc"]:
        dup = db.execute("SELECT id FROM songs WHERE isrc=? AND id<>?", (clean["isrc"], ex_id)).fetchone()
        if dup:
            raise LookupError(f"ISRC {clean['isrc']} sudah dipakai lagu {dup['id']}")
    if existing and existing["supplier_id"] != clean["supplier_id"]:
        if db.execute("SELECT 1 FROM royalties WHERE song_id=?", (existing["id"],)).fetchone() or \
           db.execute("SELECT 1 FROM licenses WHERE song_id=?", (existing["id"],)).fetchone():
            raise ValueError("Pemasok lagu tidak dapat diganti karena lagu sudah memiliki kontrak khusus/royalti")
    return clean


def list_songs_data(db, q="", supplier_id="", country=""):
    sql, params = SONG_SELECT + " WHERE 1=1", []
    if q:
        sql += " AND (s.title LIKE ? OR s.artist LIKE ? OR s.id LIKE ? OR s.album LIKE ?)"
        params += [f"%{q}%"] * 4
    if supplier_id:
        sql += " AND s.supplier_id=?"
        params.append(supplier_id)
    data = [dict(r) for r in db.execute(sql + " ORDER BY s.id", params)]
    if country:
        country = ls.normalize_country(country)
        for d in data:
            av = ls.check_availability(db, d["id"], country)
            d["ketersediaan"] = {"negara": country, "tersedia": av["tersedia"], "alasan": av["alasan"],
                                 "id_kontrak": av["kontrak"]["id_kontrak"] if av["kontrak"] else None}
    return data


@bp.get("")
@login_or_token_required
def list_songs():
    db = get_db()
    q = (request.args.get("q") or "").strip()
    supplier_id = (request.args.get("supplier_id") or "").strip()
    country = (request.args.get("negara") or request.args.get("country") or "").strip()
    available = (request.args.get("tersedia") or "").strip().lower()
    try:
        data = list_songs_data(db, q, supplier_id, country)
    except ValueError as e:
        return err(str(e), 422)
    if country and available in ("ya", "true", "1"):
        data = [d for d in data if d["ketersediaan"]["tersedia"]]
    elif country and available in ("tidak", "false", "0"):
        data = [d for d in data if not d["ketersediaan"]["tersedia"]]
    return ok(data, total=len(data))


@bp.get("/<sid>")
@login_or_token_required
def get_song(sid):
    s = one(get_db().execute(SONG_SELECT + " WHERE s.id=?", (sid,)).fetchone())
    return ok(s) if s else err(f"Lagu {sid} tidak ditemukan", 404)


@bp.get("/<sid>/availability")
@login_or_token_required
def availability(sid):
    try:
        res = ls.check_availability(get_db(), sid, request.args.get("negara", "ID"))
    except ValueError as e:
        return err(str(e), 422)
    return ok(res) if res else err(f"Lagu {sid} tidak ditemukan", 404)


@bp.post("")
@require_role("manager")
def create_song():
    db = get_db()
    try:
        data = validate(db, get_json())
    except LookupError as e:
        return err(str(e), 409)
    except ValueError as e:
        return err(str(e), 422)
    sid = next_id(db, "songs", "TRK-", 4)
    db.execute(f"INSERT INTO songs (id,{','.join(data)}) VALUES (?{',?' * len(data)})", [sid, *data.values()])
    db.commit()
    log_activity(db, "katalog", f"Lagu {sid} - {data['title']} ditambahkan")
    return ok(one(db.execute(SONG_SELECT + " WHERE s.id=?", (sid,)).fetchone()), "Lagu berhasil ditambahkan", 201)


@bp.put("/<sid>")
@require_role("manager")
def update_song(sid):
    db = get_db()
    existing = one(db.execute("SELECT * FROM songs WHERE id=?", (sid,)).fetchone())
    if not existing:
        return err(f"Lagu {sid} tidak ditemukan", 404)
    try:
        data = validate(db, get_json(), existing)
    except LookupError as e:
        return err(str(e), 409)
    except ValueError as e:
        return err(str(e), 422)
    db.execute(f"UPDATE songs SET {', '.join(k + '=?' for k in data)}, updated_at=datetime('now','localtime') "
               f"WHERE id=?", [*data.values(), sid])
    db.commit()
    log_activity(db, "katalog", f"Lagu {sid} diperbarui")
    return ok(one(db.execute(SONG_SELECT + " WHERE s.id=?", (sid,)).fetchone()), "Lagu berhasil diperbarui")


@bp.delete("/<sid>")
@require_role("manager")
def delete_song(sid):
    db = get_db()
    if not db.execute("SELECT 1 FROM songs WHERE id=?", (sid,)).fetchone():
        return err(f"Lagu {sid} tidak ditemukan", 404)
    try:
        db.execute("DELETE FROM songs WHERE id=?", (sid,))
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        return err("Lagu tidak dapat dihapus karena sudah memiliki rekap pemutaran/royalti atau kontrak khusus.", 409)
    log_activity(db, "katalog", f"Lagu {sid} dihapus")
    return ok(message=f"Lagu {sid} berhasil dihapus")
