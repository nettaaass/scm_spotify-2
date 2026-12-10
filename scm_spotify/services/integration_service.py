"""
services/integration_service.py — Komunikasi keluar SCM -> Keuangan / HRM / CRM,
pencatatan log API, cek koneksi, dan pembuat payload.

PENYESUAIAN FORMAT DENGAN KELOMPOK LAIN:
Jika kelompok lain memakai nama field berbeda, cukup ubah fungsi build_*_payload()
dan normalisasi _norm_*() di bawah. URL & path endpoint diatur lewat .env
(KEUANGAN_BASE_URL, KEUANGAN_ROYALTY_PATH, KEUANGAN_LICENSE_PATH, KEUANGAN_PAYROLL_PATH,
 HRM_BASE_URL, HRM_EMPLOYEE_PATH, HRM_LEAVE_PATH, CRM_BASE_URL, CRM_DEMAND_PATH).

AUTENTIKASI KELUAR:
Jika {SISTEM}_CLIENT_SECRET diisi, SCM meminta token OAuth2 (client_credentials) ke
{SISTEM}_BASE_URL + {SISTEM}_TOKEN_PATH, menyimpannya sampai kedaluwarsa, lalu mengirimnya
sebagai Authorization: Bearer. Jika kosong, SCM memakai {SISTEM}_API_TOKEN statis seperti biasa.
"""
import threading
import time
from datetime import datetime
from urllib.parse import urlencode

import requests
from flask import current_app

from services.money import rupiah  # noqa: F401  (dipakai juga oleh routes)
from services.purchase_service import get_purchase
from services.royalty_service import get_royalty


# ----------------------------------------------------------------- logging
def log_api(db, direction, sender, receiver, endpoint, method, status_code, message, duration_ms=None):
    db.execute(
        """INSERT INTO api_logs (direction, sender, receiver, endpoint, method, status_code, message, duration_ms)
           VALUES (?,?,?,?,?,?,?,?)""",
        (direction, sender, receiver, endpoint[:300], method, status_code, (message or "")[:500], duration_ms),
    )
    db.commit()


def log_activity(db, category, message):
    db.execute("INSERT INTO activities (category, message) VALUES (?,?)", (category, message[:300]))
    db.commit()


# ----------------------------------------------------------------- http
SYSTEM_PREFIX = {"Keuangan": "KEUANGAN", "HRM": "HRM", "CRM": "CRM"}
DEFAULT_TOKEN_TTL = 50 * 60          # dipakai jika server token tidak mengirim expires_in
_TOKEN_CACHE = {}                    # (base_url, token_path, client_id, client_secret) -> (token, kedaluwarsa)
_TOKEN_LOCK = threading.Lock()


def _headers(token, oauth=False):
    h = {"Content-Type": "application/json", "Accept": "application/json",
         "ngrok-skip-browser-warning": "true", "User-Agent": "SCM-Spotify/1.0"}
    if token:
        h["Authorization"] = f"Bearer {token}"
        if not oauth:                # token statis lama juga dikirim sebagai X-API-Key
            h["X-API-Key"] = token
    return h


def _join(base_url, path):
    return base_url.rstrip("/") + "/" + path.lstrip("/")


def _body(resp):
    try:
        return resp.json()
    except ValueError:
        return resp.text[:500]


def _auth_cfg(system):
    cfg, p = current_app.config, SYSTEM_PREFIX[system]
    return {"api_token": cfg.get(f"{p}_API_TOKEN") or "",
            "client_id": cfg.get(f"{p}_CLIENT_ID") or "",
            "client_secret": cfg.get(f"{p}_CLIENT_SECRET") or "",
            "token_path": cfg.get(f"{p}_TOKEN_PATH") or "/oauth/token"}


def _request_oauth_token(db, system, base_url, auth):
    """POST {BASE_URL}{TOKEN_PATH} grant_type=client_credentials. JSON dulu, form-urlencoded jika 400/415.
    Return (access_token|None, error|None). Setiap percobaan dicatat di Log API (tanpa secret)."""
    url, path = _join(base_url, auth["token_path"]), auth["token_path"]
    form = {"grant_type": "client_credentials", "client_id": auth["client_id"],
            "client_secret": auth["client_secret"]}
    headers = {"Accept": "application/json", "ngrok-skip-browser-warning": "true", "User-Agent": "SCM-Spotify/1.0"}
    for fmt, kwargs in (("JSON", {"json": form}), ("form", {"data": form})):
        t0 = time.time()
        try:
            resp = requests.post(url, headers=headers, timeout=current_app.config["HTTP_TIMEOUT"], **kwargs)
        except requests.RequestException as e:
            msg = f"Tidak dapat terhubung ke {system} untuk meminta token OAuth: {e.__class__.__name__}"
            log_api(db, "KELUAR", "SCM", system, path, "POST", None, msg, int((time.time() - t0) * 1000))
            return None, msg
        ms, body = int((time.time() - t0) * 1000), _body(resp)
        if fmt == "JSON" and resp.status_code in (400, 415):
            log_api(db, "KELUAR", "SCM", system, path, "POST", resp.status_code,
                    "Token OAuth (JSON) ditolak, diulang sebagai form-urlencoded", ms)
            continue
        if not 200 <= resp.status_code < 300:
            msg = f"Permintaan token OAuth ditolak {system} (HTTP {resp.status_code}): {str(body)[:200]}"
            log_api(db, "KELUAR", "SCM", system, path, "POST", resp.status_code, msg, ms)
            return None, msg
        token = _pick(body, "access_token")
        if not token:
            msg = f"Respons token OAuth dari {system} tidak berisi access_token"
            log_api(db, "KELUAR", "SCM", system, path, "POST", resp.status_code, msg, ms)
            return None, msg
        try:
            ttl = int(float(_pick(body, "expires_in")))
        except (TypeError, ValueError):
            ttl = DEFAULT_TOKEN_TTL
        ttl = ttl if ttl > 0 else DEFAULT_TOKEN_TTL
        key = (base_url.rstrip("/"), path, auth["client_id"], auth["client_secret"])
        with _TOKEN_LOCK:
            _TOKEN_CACHE[key] = (token, time.time() + ttl - min(30, ttl // 10))  # sedikit lebih awal dari batas
        log_api(db, "KELUAR", "SCM", system, path, "POST", resp.status_code,
                f"Token OAuth diterima ({fmt}, berlaku {ttl} detik)", ms)
        return token, None
    return None, f"Permintaan token OAuth ditolak {system}"  # tidak tercapai; jaga-jaga


def forget_tokens():
    """Lupakan semua token OAuth yang tersimpan (dipakai saat reset data demo)."""
    with _TOKEN_LOCK:
        _TOKEN_CACHE.clear()


def _oauth_token(db, system, base_url, auth, fresh=False):
    """Token OAuth dari cache, atau minta baru jika belum ada / kedaluwarsa / fresh=True."""
    key = (base_url.rstrip("/"), auth["token_path"], auth["client_id"], auth["client_secret"])
    with _TOKEN_LOCK:
        if fresh:
            _TOKEN_CACHE.pop(key, None)
        cached = _TOKEN_CACHE.get(key)
    if cached and cached[1] > time.time():
        return cached[0], None
    return _request_oauth_token(db, system, base_url, auth)


def call_external(db, system, method, base_url, path, payload=None):
    """
    Panggil API sistem lain + catat ke api_logs. Autentikasi (OAuth atau token statis) dipilih dari .env.
    Return (ok: bool, status_code: int|None, body: dict|str|None, error: str|None)
    """
    if not base_url:
        msg = f"URL {system} belum dikonfigurasi di .env"
        log_api(db, "KELUAR", "SCM", system, path, method, None, msg)
        return False, None, None, msg
    auth = _auth_cfg(system)
    use_oauth = bool(auth["client_secret"])
    url = _join(base_url, path)

    def send(fresh_token=False):
        if use_oauth:
            token, token_err = _oauth_token(db, system, base_url, auth, fresh=fresh_token)
            if not token:
                log_api(db, "KELUAR", "SCM", system, path, method, None, f"Dibatalkan: {token_err}")
                return None, 0, token_err
        else:
            token = auth["api_token"]
        t0 = time.time()
        try:
            resp = requests.request(method, url, headers=_headers(token, use_oauth), json=payload,
                                    timeout=current_app.config["HTTP_TIMEOUT"])
            return resp, int((time.time() - t0) * 1000), None
        except requests.RequestException as e:
            ms = int((time.time() - t0) * 1000)
            msg = f"Tidak dapat terhubung ke {system}: {e.__class__.__name__}"
            log_api(db, "KELUAR", "SCM", system, path, method, None, msg, ms)
            return None, ms, msg

    resp, ms, error = send()
    if use_oauth and resp is not None and resp.status_code == 401:
        log_api(db, "KELUAR", "SCM", system, path, method, 401, "Token OAuth ditolak, meminta token baru", ms)
        resp, ms, error = send(fresh_token=True)
    if resp is None:
        return False, None, None, error
    body = _body(resp)
    ok = 200 <= resp.status_code < 300
    note = "Berhasil" if ok else f"Ditolak: {str(body)[:200]}"
    log_api(db, "KELUAR", "SCM", system, path, method, resp.status_code, note, ms)
    return ok, resp.status_code, body, None if ok else f"HTTP {resp.status_code}: {str(body)[:200]}"


def download_file(db, system, path):
    """GET file (mis. PDF) dari sistem lain dengan autentikasi yang sama seperti call_external
    (OAuth + minta token baru sekali saat 401, atau token statis). Body tidak dipotong.
    Return (bytes|None, content_type|None, error|None). Dicatat di Log API tanpa isi file."""
    cfg = current_app.config
    base_url = cfg.get(f"{SYSTEM_PREFIX[system]}_BASE_URL")
    if not base_url:
        msg = f"URL {system} belum dikonfigurasi di .env"
        log_api(db, "KELUAR", "SCM", system, path, "GET", None, msg)
        return None, None, msg
    auth = _auth_cfg(system)
    use_oauth = bool(auth["client_secret"])
    url = _join(base_url, path)

    def get(fresh=False):
        if use_oauth:
            token, token_err = _oauth_token(db, system, base_url, auth, fresh=fresh)
            if not token:
                return None, 0, token_err
        else:
            token = auth["api_token"]
        headers = {**_headers(token, use_oauth), "Accept": "application/pdf, application/json"}
        headers.pop("Content-Type", None)
        t0 = time.time()
        try:
            r = requests.get(url, headers=headers, timeout=cfg["HTTP_TIMEOUT"])
            return r, int((time.time() - t0) * 1000), None
        except requests.RequestException as e:
            return None, int((time.time() - t0) * 1000), f"Tidak dapat terhubung ke {system}: {e.__class__.__name__}"

    resp, ms, error = get()
    if use_oauth and resp is not None and resp.status_code == 401:
        log_api(db, "KELUAR", "SCM", system, path, "GET", 401, "Token OAuth ditolak, meminta token baru", ms)
        resp, ms, error = get(fresh=True)
    if resp is None:
        log_api(db, "KELUAR", "SCM", system, path, "GET", None, error, ms)
        return None, None, error
    ctype = resp.headers.get("Content-Type", "")
    if resp.status_code == 200 and resp.content:
        log_api(db, "KELUAR", "SCM", system, path, "GET", 200, f"Unduh file ({len(resp.content) // 1024 + 1} KB)", ms)
        return resp.content, ctype.split(";")[0] or "application/octet-stream", None
    detail = str(_body(resp))[:200]
    log_api(db, "KELUAR", "SCM", system, path, "GET", resp.status_code, f"Ditolak: {detail}", ms)
    return None, None, f"HTTP {resp.status_code}: {detail}"


def _pick(body, *keys):
    """Ambil referensi dari respons sistem lain (format respons bisa berbeda-beda)."""
    if not isinstance(body, dict):
        return None
    sources = [body]
    if isinstance(body.get("data"), dict):
        sources.insert(0, body["data"])
    for src in sources:
        for k in keys:
            if src.get(k):
                return str(src[k])
    return None


# ----------------------------------------------------------------- payload builders
def callback_url(path):
    base = current_app.config["PUBLIC_BASE_URL"] or current_app.config["SCM_INTERNAL_URL"]
    return base.rstrip("/") + path


def build_finance_payload(royalty, supplier):
    return {
        "sumber": "SCM",
        "id_royalti": royalty["id"],
        "periode": royalty["period"],
        "pemasok": _supplier_block(supplier),
        "rincian": {
            "id_lagu": royalty["song_id"],
            "judul_lagu": royalty["song_title"],
            "artis": royalty["song_artist"],
            "negara": royalty["country"],
            "id_kontrak": royalty["license_id"],
            "jumlah_pemutaran": royalty["play_count"],
            "tarif_per_pemutaran": rupiah(royalty["rate"]),
            "rumus": f"{royalty['play_count']} x {royalty['rate']:g} = {royalty['amount']:g}",
        },
        "total_royalti": rupiah(royalty["amount"]),
        "mata_uang": current_app.config["CURRENCY"],
        "tanggal_pengajuan": datetime.now().isoformat(timespec="seconds"),
        "callback_status_url": callback_url(f"/v1/royalti/{royalty['id']}/status"),
    }


def _supplier_block(supplier):
    return {
        "id_pemasok": supplier["id"],
        "nama": supplier["name"],
        "alamat": supplier["address"],
        "email": supplier.get("contact_email"),
        "rekening": {
            "bank": supplier["bank_name"],
            "nomor_rekening": supplier["account_number"],
            "atas_nama": supplier["account_holder"],
        },
    }


def build_license_purchase_payload(purchase, supplier, license_row):
    return {
        "sumber": "SCM",
        "jenis": "pembelian_lisensi",
        "id_pembelian": purchase["id"],
        "id_negosiasi": purchase["negotiation_id"],
        "pemasok": _supplier_block(supplier),
        "kontrak": {
            "id_kontrak": license_row["id"],
            "tanggal_mulai": license_row["start_date"],
            "tanggal_berakhir": license_row["end_date"],
            "wilayah": license_row["territories"].split(","),
            "tarif_royalti": rupiah(license_row["royalty_rate"]),
        },
        "nominal": rupiah(purchase["amount"]),
        "mata_uang": current_app.config["CURRENCY"],
        "tanggal_pengajuan": datetime.now().isoformat(timespec="seconds"),
        "callback_status_url": callback_url(f"/v1/pembelian-lisensi/{purchase['id']}/status"),
    }


# ----------------------------------------------------------------- SCM -> Keuangan (tagihan)
SUBMITTABLE = ("belum diajukan", "gagal kirim", "ditolak")


def _royalty_payload(db, r):
    supplier = dict(db.execute("SELECT * FROM suppliers WHERE id=?", (r["supplier_id"],)).fetchone())
    return build_finance_payload(r, supplier)


def _purchase_payload(db, p):
    supplier = dict(db.execute("SELECT * FROM suppliers WHERE id=?", (p["supplier_id"],)).fetchone())
    lic = dict(db.execute("SELECT * FROM licenses WHERE id=?", (p["license_id"],)).fetchone())
    return build_license_purchase_payload(p, supplier, lic)


# Jenis tagihan ke Keuangan. Alur status & kirim ulang sama untuk keduanya.
BILLING_KINDS = {
    "royalti": {"table": "royalties", "label": "Royalti", "category": "royalti",
                "get": get_royalty, "payload": _royalty_payload, "path_key": "KEUANGAN_ROYALTY_PATH"},
    "pembelian": {"table": "license_purchases", "label": "Pembelian lisensi", "category": "pembelian",
                  "get": get_purchase, "payload": _purchase_payload, "path_key": "KEUANGAN_LICENSE_PATH"},
}


def submit_billing(db, kind, rec_id):
    """Kirim tagihan (royalti / pembelian lisensi) ke Keuangan. Return (ok, message, record_dict)."""
    k = BILLING_KINDS[kind]
    r = k["get"](db, rec_id)
    if not r:
        return False, f"{k['label']} {rec_id} tidak ditemukan", None
    if r["payment_status"] not in SUBMITTABLE:
        return False, f"{k['label']} {rec_id} berstatus '{r['payment_status']}', tidak dapat diajukan ulang", r
    payload = k["payload"](db, r)
    cfg = current_app.config
    ok, code, body, err = call_external(db, "Keuangan", "POST", cfg["KEUANGAN_BASE_URL"],
                                        cfg[k["path_key"]], payload)
    # 409 = tagihan dengan id ini sudah tercatat di Keuangan (mis. kiriman sebelumnya sampai tetapi jawabannya
    # hilang karena timeout/ngrok putus). Anggap terkirim agar tidak macet di 'gagal kirim'.
    already = code == 409
    if ok or already:
        ref = _pick(body, "id_tagihan", "utang_id", "id_transaksi", "id", "referensi", "invoice_id") or rec_id
        db.execute(f"""UPDATE {k['table']} SET payment_status='diajukan', finance_ref=?, submitted_at=datetime('now','localtime'),
                      submit_attempts=submit_attempts+1, last_error=NULL, updated_at=datetime('now','localtime')
                      WHERE id=?""", (ref, rec_id))
        db.commit()
        note = " (sudah tercatat sebelumnya di Keuangan)" if already else ""
        log_activity(db, k["category"], f"{k['label']} {rec_id} diajukan ke Keuangan (ref: {ref}){note}")
        return True, f"{k['label']} {rec_id} berhasil diajukan ke Keuangan{note}", k["get"](db, rec_id)
    db.execute(f"""UPDATE {k['table']} SET payment_status='gagal kirim', submit_attempts=submit_attempts+1,
                  last_error=?, updated_at=datetime('now','localtime') WHERE id=?""", (err, rec_id))
    db.commit()
    log_activity(db, k["category"], f"Gagal mengajukan {k['label'].lower()} {rec_id}: {err}")
    return False, f"Gagal mengirim ke Keuangan: {err}. Status disimpan 'gagal kirim', silakan kirim ulang.", \
        k["get"](db, rec_id)


def submit_royalty(db, royalty_id):
    """Kirim tagihan royalti ke Keuangan. Return (ok, message, royalty_dict)."""
    return submit_billing(db, "royalti", royalty_id)


def submit_license_purchase(db, purchase_id):
    """Kirim tagihan pembelian lisensi ke Keuangan. Return (ok, message, purchase_dict)."""
    return submit_billing(db, "pembelian", purchase_id)


# ----------------------------------------------------------------- baca data HRM / Keuangan / CRM
def _with_query(path, **params):
    q = urlencode({k: v for k, v in params.items() if v not in (None, "")})
    return path + (("&" if "?" in path else "?") + q if q else "")


def extract_list(body, *keys):
    """Parser toleran: data boleh list di root, di 'data', atau di salah satu key (mis. 'pegawai')."""
    if isinstance(body, list):
        return body
    if not isinstance(body, dict):
        return None
    for src in (body.get("data"), body):
        if isinstance(src, list):
            return src
        if isinstance(src, dict):
            for k in (*keys, "items", "data", "hasil", "results"):
                if isinstance(src.get(k), list):
                    return src[k]
    return None


def extract_obj(body):
    """Ambil objek data dari respons: {data:{...}} atau objek di root."""
    if isinstance(body, dict):
        return body["data"] if isinstance(body.get("data"), dict) else body
    return {}


def _first(d, *keys, default=None):
    for k in keys:
        if isinstance(d, dict) and d.get(k) not in (None, ""):
            return d[k]
    return default


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _norm_employee(e):
    return {
        "id_pegawai": str(_first(e, "id_pegawai", "id_karyawan", "karyawan_id", "employee_id", "id", default="")),
        "nama": _first(e, "nama", "nama_pegawai", "name", default="-"),
        "jabatan": _first(e, "jabatan", "posisi", "position", default="-"),
        "divisi": _first(e, "divisi", "department", "departemen", default="-"),
        "status": str(_first(e, "status", "status_kehadiran", "status_kerja", default="aktif")).strip().lower(),
    }


def _norm_leave(c):
    return {
        "id_cuti": _first(c, "id_cuti", "id", "leave_id"),
        "id_pegawai": _first(c, "id_pegawai", "karyawan_id", "id_karyawan", "employee_id"),
        "jenis_cuti": _first(c, "jenis_cuti", "jenis", "type", default="-"),
        "tanggal_mulai": _first(c, "tanggal_mulai", "mulai", "start_date"),
        "tanggal_selesai": _first(c, "tanggal_selesai", "selesai", "end_date"),
        "alasan": _first(c, "alasan", "keterangan", "reason", default=""),
        "status": str(_first(c, "status", "status_cuti", default="diajukan")).strip().lower(),
        "diajukan_pada": _first(c, "diajukan_pada", "tanggal_pengajuan", "created_at"),
    }


def _norm_payroll(p):
    return {
        "periode": _first(p, "periode", "bulan", "period", default="-"),
        "gaji_pokok": _num(_first(p, "gaji_pokok", "basic_salary", default=0)),
        "tunjangan": _num(_first(p, "tunjangan", "allowance", default=0)),
        "potongan": _num(_first(p, "potongan", "deduction", default=0)),
        "total": _num(_first(p, "total", "gaji_bersih", "take_home_pay", default=0)),
        "status_bayar": str(_first(p, "status_bayar", "status", default="-")).strip().lower(),
    }


def _norm_demand(d):
    return {
        "judul": _first(d, "judul", "judul_lagu", "title", default="-"),
        "artis": _first(d, "artis", "artist", default="-"),
        "jumlah_permintaan": int(_num(_first(d, "jumlah_permintaan", "jumlah", "total", default=0))),
        "negara": _first(d, "negara", "country", default="-"),
    }


def fetch_employees(db):
    """GET HRM daftar pegawai divisi SCM. Return (ok, list|None, error)."""
    cfg = current_app.config
    ok, code, body, err = call_external(db, "HRM", "GET", cfg["HRM_BASE_URL"],
                                        _with_query(cfg["HRM_EMPLOYEE_PATH"], divisi=cfg["HRM_DIVISION"]))
    if not ok:
        return False, None, err
    items = extract_list(body, "pegawai", "employees", "karyawan")
    if items is None:
        return False, None, "Format respons daftar pegawai dari HRM tidak dikenali"
    return True, [_norm_employee(e) for e in items if isinstance(e, dict)], None


def submit_leave(db, employee_id, data):
    """POST pengajuan cuti ke HRM. Return (ok, dict|None, error)."""
    cfg = current_app.config
    payload = {"sumber": "SCM", "id_pegawai": employee_id, **data}
    ok, code, body, err = call_external(db, "HRM", "POST", cfg["HRM_BASE_URL"], cfg["HRM_LEAVE_PATH"], payload)
    if not ok:
        return False, None, err
    obj = extract_obj(body)
    res = _norm_leave({**payload, **obj})
    res["id_cuti"] = _pick(body, "id_cuti", "id", "leave_id") or res["id_cuti"]
    return True, res, None


def fetch_leave(db, employee_id):
    cfg = current_app.config
    ok, code, body, err = call_external(db, "HRM", "GET", cfg["HRM_BASE_URL"],
                                        _with_query(cfg["HRM_LEAVE_PATH"], id_pegawai=employee_id))
    if not ok:
        return False, None, err
    items = extract_list(body, "cuti", "riwayat", "leaves")
    if items is None:
        return False, None, "Format respons riwayat cuti dari HRM tidak dikenali"
    return True, [_norm_leave(c) for c in items if isinstance(c, dict)], None


def fetch_payroll(db, employee_id):
    cfg = current_app.config
    ok, code, body, err = call_external(db, "Keuangan", "GET", cfg["KEUANGAN_BASE_URL"],
                                        _with_query(cfg["KEUANGAN_PAYROLL_PATH"], id_pegawai=employee_id))
    if not ok:
        return False, None, err
    items = extract_list(body, "gaji", "payroll", "riwayat")
    if items is None:
        return False, None, "Format respons data gaji dari Keuangan tidak dikenali"
    return True, [_norm_payroll(p) for p in items if isinstance(p, dict)], None


def fetch_license_demand(db):
    """GET CRM permintaan lisensi (opsional). Return (ok, list|None, error).
    CRM_DEMAND_PATH kosong -> fitur nonaktif: (True, [], None) tanpa memanggil CRM."""
    cfg = current_app.config
    if not cfg["CRM_DEMAND_PATH"]:
        return True, [], None
    ok, code, body, err = call_external(db, "CRM", "GET", cfg["CRM_BASE_URL"], cfg["CRM_DEMAND_PATH"])
    if not ok:
        return False, None, err
    items = extract_list(body, "permintaan", "permintaan_lisensi", "demand")
    if items is None:
        return False, None, "Format respons permintaan lisensi dari CRM tidak dikenali"
    return True, [_norm_demand(d) for d in items if isinstance(d, dict)], None


# ----------------------------------------------------------------- tugas negosiasi di HRM
def hrm_task_enabled():
    return bool(current_app.config["HRM_TASK_PATH"])


def create_hrm_task(db, ref, judul, tenggat):
    """POST /v1/tugas ke HRM (HRM memilih karyawan divisi HRM_DIVISION).
    Return (ok, {tugas_id, karyawan_id, nama_karyawan, status}|None, error). 409 (ref sudah ada) = ok."""
    cfg = current_app.config
    payload = {"ref": ref, "dari": "scm", "divisi": cfg["HRM_DIVISION"], "tenggat": tenggat, "judul": judul[:200]}
    ok, code, body, err = call_external(db, "HRM", "POST", cfg["HRM_BASE_URL"], cfg["HRM_TASK_PATH"], payload)
    if not ok and code != 409:
        return False, None, err
    obj = extract_obj(body)
    data = {"tugas_id": _pick(body, "tugas_id", "id"), "karyawan_id": _pick(body, "karyawan_id", "id_pegawai"),
            "nama_karyawan": obj.get("nama_karyawan") or obj.get("nama"), "status": obj.get("status")}
    if not data["tugas_id"]:
        return False, None, "Respons HRM untuk tugas tidak berisi tugas_id"
    return True, data, None


def fetch_hrm_task(db, tugas_id):
    """GET /v1/tugas/{id}. Return (ok, dict|None, error)."""
    cfg = current_app.config
    path = cfg["HRM_TASK_PATH"].rstrip("/") + "/" + tugas_id
    ok, code, body, err = call_external(db, "HRM", "GET", cfg["HRM_BASE_URL"], path)
    if not ok:
        return False, None, err
    obj = extract_obj(body)
    return True, {"tugas_id": obj.get("tugas_id") or tugas_id, "status": obj.get("status"),
                  "karyawan_id": _pick(body, "karyawan_id", "id_pegawai"),
                  "nama_karyawan": obj.get("nama_karyawan") or obj.get("nama")}, None


def update_hrm_task_status(db, tugas_id, status, hasil=None, catatan=None):
    """Majukan status tugas di HRM jika HRM_TASK_STATUS_PATH diisi. Return (ok, error); (None, None) jika nonaktif.
    409 (tugas sudah di status itu / sudah selesai) dianggap ok."""
    cfg = current_app.config
    if not cfg["HRM_TASK_STATUS_PATH"]:
        return None, None
    path = cfg["HRM_TASK_STATUS_PATH"].replace("{id}", tugas_id)
    payload = {"status": status}
    if hasil:
        payload["hasil"] = hasil
    if catatan:
        payload["catatan"] = str(catatan)[:500]
    ok, code, body, err = call_external(db, "HRM", "PUT", cfg["HRM_BASE_URL"], path, payload)
    return (True, None) if ok or code == 409 else (False, err)


# ----------------------------------------------------------------- connection status
def _ping(base_url, path):
    if not base_url:
        return {"status": "belum dikonfigurasi", "online": False, "url": None}
    url = base_url.rstrip("/") + "/" + path.lstrip("/")
    t0 = time.time()
    try:
        # ngrok kadang lambat ~3 detik; batas terlalu pendek membuat indikator berkedip merah
        r = requests.get(url, headers=_headers(None), timeout=min(current_app.config["HTTP_TIMEOUT"], 8))
    except requests.RequestException:
        return {"status": "tidak terhubung", "online": False, "url": base_url}
    ms = int((time.time() - t0) * 1000)
    ngrok_err = r.headers.get("Ngrok-Error-Code")  # mis. ERR_NGROK_3200 = tunnel kelompok lain offline
    if ngrok_err:
        return {"status": f"ngrok offline ({ngrok_err})", "online": False, "http": r.status_code, "ms": ms,
                "url": base_url}
    online = 200 <= r.status_code < 300  # 404/401 berarti path health salah, bukan terhubung
    return {"status": "terhubung" if online else f"error (HTTP {r.status_code})", "online": online,
            "http": r.status_code, "ms": ms, "url": base_url}


def connection_status(db):
    cfg = current_app.config
    mock_root = "/mock/"
    res = {
        "CRM": _ping(cfg["CRM_BASE_URL"], cfg["CRM_HEALTH_PATH"]),
        "HRM": _ping(cfg["HRM_BASE_URL"], cfg["HRM_HEALTH_PATH"]),
        "Keuangan": _ping(cfg["KEUANGAN_BASE_URL"], cfg["KEUANGAN_HEALTH_PATH"]),
    }
    for k, v in res.items():
        v["mock"] = bool(v.get("url") and mock_root in v["url"])
        last = db.execute(
            "SELECT created_at FROM api_logs WHERE sender LIKE ? OR receiver LIKE ? ORDER BY id DESC LIMIT 1",
            (k + "%", k + "%")).fetchone()
        v["aktivitas_terakhir"] = last["created_at"] if last else None
    return res
