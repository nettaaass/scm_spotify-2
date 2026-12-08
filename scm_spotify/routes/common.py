"""
routes/common.py — Helper bersama: autentikasi, hak akses peran, format respons JSON, validasi.

Peran:
  manager : semua aksi (kelola master data, ajukan ke Keuangan, kelola negosiasi)
  pegawai : hanya melihat data, mengerjakan negosiasi miliknya, cuti & gaji sendiri
Akses dengan SCM_API_TOKEN (Postman / sistem lain) ke /api/* diperlakukan sebagai Manager.
"""
import hmac
import re
from functools import wraps

from flask import current_app, g, jsonify, request, session

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def ok(data=None, message="Berhasil", code=200, **extra):
    body = {"status": "sukses", "pesan": message}
    if data is not None:
        body["data"] = data
    body.update(extra)
    return jsonify(body), code


def err(message, code=400, detail=None):
    body = {"status": "error", "kode": code, "pesan": message}
    if detail is not None:
        body["detail"] = detail
    return jsonify(body), code


def get_json():
    data = request.get_json(silent=True)
    if data is None:
        raise ValueError("Body request harus berupa JSON yang valid (Content-Type: application/json)")
    if not isinstance(data, dict):
        raise ValueError("Body JSON harus berupa objek {...}")
    return data


def extract_token():
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.headers.get("X-API-Key", "").strip()


def valid_token():
    tok = extract_token()
    return bool(tok) and hmac.compare_digest(tok, current_app.config["SCM_API_TOKEN"])


def caller_system():
    """Nama sistem pemanggil (untuk log). Bisa diisi header X-Client-System: CRM/HRM/Keuangan."""
    name = request.headers.get("X-Client-System", "").strip()
    if name:
        return name[:30]
    if session.get("user_id"):
        return "Dashboard"
    return "Klien API"


def current_user():
    """Pengguna yang sedang mengakses: dari session login, atau Manager bila memakai token API.
    Return dict {id, username, full_name, role, hrm_employee_id, via_token} atau None."""
    if "current_user" in g:
        return g.current_user
    from database.db import get_db  # impor lokal agar tidak terjadi impor melingkar

    user = None
    uid = session.get("user_id")
    db = get_db()
    if uid:
        r = db.execute("SELECT id, username, full_name, role, hrm_employee_id FROM users WHERE id=? AND active=1",
                       (uid,)).fetchone()
        if r:
            user = {**dict(r), "via_token": False}
        else:
            session.clear()  # akun dinonaktifkan / dihapus setelah login
    if user is None and valid_token():
        r = db.execute("SELECT id, username, full_name, role, hrm_employee_id FROM users "
                       "WHERE role='manager' AND active=1 ORDER BY id LIMIT 1").fetchone()
        base = dict(r) if r else {"id": None, "username": "api", "hrm_employee_id": None}
        user = {**base, "full_name": "Klien API (token)", "role": "manager", "via_token": True}
    g.current_user = user
    return user


def is_manager():
    u = current_user()
    return bool(u and u["role"] == "manager")


ROLE_LABEL = {"manager": "Manager", "pegawai": "Pegawai"}


def require_role(*roles):
    """Dekorator hak akses: @require_role('manager'). 401 jika belum login, 403 jika peran tidak sesuai."""
    def deco(f):
        @wraps(f)
        def wrapper(*a, **kw):
            u = current_user()
            if not u:
                return err("Silakan login ke dashboard atau sertakan token API", 401)
            if u["role"] not in roles:
                g.log_msg = "Ditolak: hak akses tidak cukup"
                return err("Akses ditolak: aksi ini hanya untuk " +
                           " / ".join(ROLE_LABEL.get(r, r) for r in roles), 403)
            return f(*a, **kw)
        return wrapper
    return deco


def token_required(f):
    """Untuk endpoint /v1 (dipakai sistem lain): wajib token. Session login dashboard juga diterima."""
    @wraps(f)
    def wrapper(*a, **kw):
        if valid_token() or current_user():
            return f(*a, **kw)
        g.log_msg = "Ditolak: token tidak valid / tidak ada"
        return err("Token API tidak valid atau tidak dikirim. Gunakan header "
                   "'Authorization: Bearer <token>' atau 'X-API-Key: <token>'", 401)
    return wrapper


def login_or_token_required(f):
    """Untuk endpoint /api (dipakai dashboard): session login ATAU token API."""
    @wraps(f)
    def wrapper(*a, **kw):
        if current_user():
            return f(*a, **kw)
        return err("Silakan login ke dashboard atau sertakan token API", 401)
    return wrapper


def req_str(data, key, label, max_len=200, required=True):
    val = data.get(key)
    if val is None or str(val).strip() == "":
        if required:
            raise ValueError(f"{label} wajib diisi")
        return None
    val = str(val).strip()
    if len(val) > max_len:
        raise ValueError(f"{label} maksimal {max_len} karakter")
    return val


def opt_int(data, key, label, lo=None, hi=None):
    val = data.get(key)
    if val is None or str(val).strip() == "":
        return None
    try:
        n = int(str(val).strip())
    except ValueError:
        raise ValueError(f"{label} harus berupa angka bulat") from None
    if (lo is not None and n < lo) or (hi is not None and n > hi):
        raise ValueError(f"{label} harus di antara {lo} dan {hi}")
    return n
