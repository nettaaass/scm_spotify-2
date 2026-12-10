"""
routes/common.py — Helper bersama: autentikasi, hak akses peran, format respons JSON, validasi.

Peran:
  manager : semua aksi (kelola master data, ajukan ke Keuangan, kelola negosiasi)
  pegawai : hanya melihat data, mengerjakan negosiasi miliknya, cuti & gaji sendiri
Akses dengan SCM_API_TOKEN (Postman / sistem lain) ke /api/* diperlakukan sebagai Manager.
Token OAuth (dari POST /oauth/token) dan client_secret SCM_CLIENTS hanya berlaku untuk /v1/*, tidak memberi akses /api/*.
"""
import hashlib
import hmac
import re
from functools import wraps

from flask import current_app, g, jsonify, request, session
from itsdangerous import BadSignature, URLSafeTimedSerializer

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def ok(data=None, message="Berhasil", code=200, **extra):
    body = {"status": "sukses", "pesan": message}
    if data is not None:
        body["data"] = data
    body.update(extra)
    return jsonify(body), code


def err(message, code=400, detail=None):
    body = {"status": "error", "kode": code, "pesan": message, "error": message}  # "error" = format kontrak bersama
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
    """True jika request membawa SCM_API_TOKEN statis (lama). Memberi akses /v1/* dan /api/* (Manager)."""
    tok = extract_token()
    return bool(tok) and hmac.compare_digest(tok.encode(), current_app.config["SCM_API_TOKEN"].encode())


# ----------------------------------------------------------------- OAuth2 client credentials (sisi SCM)
CLIENT_LABEL = {"crm": "CRM", "hrm": "HRM", "keuangan": "Keuangan"}


def _oauth_serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="scm-oauth-access-token")


def _secret_tag(secret):
    """Sidik jari pendek secret: token lama otomatis batal jika secret client diganti di .env."""
    return hashlib.sha256(secret.encode()).hexdigest()[:12]


def check_client(client_id, client_secret):
    expected = current_app.config["SCM_CLIENTS"].get(client_id)
    return expected is not None and hmac.compare_digest(client_secret.encode(), expected.encode())


def issue_client_token(client_id):
    secret = current_app.config["SCM_CLIENTS"][client_id]
    return _oauth_serializer().dumps({"cid": client_id, "sv": _secret_tag(secret)})


def _client_from_secret(tok):
    """Token statis per kelompok: client_secret dari SCM_CLIENTS dikirim langsung sebagai Bearer / X-API-Key.
    Dipakai kelompok yang kodenya memanggil SCM dengan token tetap (bukan OAuth). Return client_id atau None."""
    found = None
    for cid, secret in current_app.config["SCM_CLIENTS"].items():
        if hmac.compare_digest(tok.encode(), secret.encode()):  # cek semua client: waktu tidak bocorkan urutan
            found = cid
    return found


def partner_client():
    """client_id sistem lain pada request ini, dari token OAuth yang valid & belum kedaluwarsa,
    atau dari client_secret SCM_CLIENTS yang dikirim langsung sebagai token statis. None jika tidak ada."""
    if "partner_client" in g:
        return g.partner_client
    cid, tok = None, extract_token()
    if tok:
        cid = _client_from_secret(tok)
    if tok and not cid:
        try:
            data = _oauth_serializer().loads(tok, max_age=current_app.config["OAUTH_TOKEN_TTL"])
            secret = current_app.config["SCM_CLIENTS"].get(data.get("cid"))
            if secret is not None and data.get("sv") == _secret_tag(secret):
                cid = data["cid"]
        except (BadSignature, AttributeError, TypeError):  # SignatureExpired turunan BadSignature
            pass
    g.partner_client = cid
    return cid


def client_label(client_id):
    return CLIENT_LABEL.get((client_id or "").lower(), client_id) if client_id else None


def caller_system():
    """Nama sistem pemanggil (untuk log). Bisa diisi header X-Client-System: CRM/HRM/Keuangan."""
    name = request.headers.get("X-Client-System", "").strip()
    if name:
        return name[:30]
    cid = partner_client() or g.get("oauth_token_client")
    if cid:
        return client_label(cid)[:30]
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
    """Untuk endpoint /v1 (dipakai sistem lain): wajib token OAuth, client_secret kelompok (token statis),
    atau SCM_API_TOKEN. Session login dashboard juga diterima."""
    @wraps(f)
    def wrapper(*a, **kw):
        if valid_token() or partner_client() or current_user():
            return f(*a, **kw)
        g.log_msg = "Ditolak: token tidak valid / kedaluwarsa / tidak ada"
        return err("Token API tidak valid, kedaluwarsa, atau tidak dikirim. Kirim 'Authorization: Bearer <token>' "
                   "atau 'X-API-Key: <token>', dengan token = client_secret dari SCM, atau access_token dari "
                   "POST /oauth/token", 401)
    return wrapper


def external_or_manager():
    """Untuk aksi /v1 yang memicu proses (mis. ajukan ke Keuangan): sistem lain (token) atau Manager."""
    u = current_user()
    return valid_token() or bool(partner_client()) or bool(u and u["role"] == "manager")


def login_or_token_required(f):
    """Untuk endpoint /api (dipakai dashboard): session login ATAU token API."""
    @wraps(f)
    def wrapper(*a, **kw):
        if current_user():
            return f(*a, **kw)
        return err("Silakan login ke dashboard atau sertakan token API", 401)
    return wrapper


NOT_SUBMITTED = ("belum diajukan", "gagal kirim")


def finance_pdf(label, rec, rec_id, path_key):
    """Unduh PDF tagihan dari Keuangan (voucher sebelum dibayar, bukti bayar sesudahnya) dan teruskan ke browser.
    path_key: KEUANGAN_ROYALTY_PATH / KEUANGAN_LICENSE_PATH -> GET {path}/{id}/pdf. ?lihat=1 = buka di browser."""
    import io

    from flask import send_file

    from database.db import get_db
    from services.integration_service import download_file

    if not rec:
        return err(f"{label} {rec_id} tidak ditemukan", 404)
    if rec["payment_status"] in NOT_SUBMITTED:
        return err(f"{label} {rec_id} belum diajukan ke Keuangan, jadi PDF-nya belum ada", 409)
    path = current_app.config[path_key].rstrip("/") + f"/{rec['id']}/pdf"
    content, _ctype, error = download_file(get_db(), "Keuangan", path)
    if error:
        return err(f"PDF {label.lower()} {rec_id} tidak dapat diambil dari Keuangan ({error})", 502)
    inline = (request.args.get("lihat") or "").lower() in ("1", "true", "ya")
    return send_file(io.BytesIO(content), mimetype="application/pdf", as_attachment=not inline,
                     download_name=f"{rec['id']}.pdf")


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
