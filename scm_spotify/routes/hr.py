"""
routes/hr.py — Layanan mandiri pengguna: cuti (HRM), gaji (Keuangan), dan notifikasi dashboard.
Prefix: /api/leave, /api/payroll, /api/payroll/<periode>/pdf, /api/notifications

SCM TIDAK menyimpan data cuti maupun gaji: setiap permintaan diteruskan ke sistem
tujuan memakai hrm_employee_id pengguna yang login. Jika sistem tujuan gagal -> 502.
"""
import io
import re

from flask import Blueprint, current_app, request, send_file

from database.db import get_db, rows
from routes.common import current_user, err, get_json, login_or_token_required, ok, req_str
from services import license_service as ls
from services.integration_service import (_with_query, download_file, fetch_leave, fetch_payroll, log_activity,
                                          submit_leave)

bp = Blueprint("hr", __name__, url_prefix="/api")

LEAVE_TYPES = ("tahunan", "sakit", "penting", "melahirkan", "lainnya")


def _employee_id():
    u = current_user()
    if not u or not u.get("hrm_employee_id"):
        return None
    return u["hrm_employee_id"]


NO_EMP = "Akun Anda belum terhubung ke ID pegawai HRM (hrm_employee_id kosong)"


# ----------------------------------------------------------------- cuti
@bp.get("/leave")
@login_or_token_required
def list_leave():
    emp = _employee_id()
    if not emp:
        return err(NO_EMP, 422)
    success, items, error = fetch_leave(get_db(), emp)
    if not success:
        return err(f"Riwayat cuti tidak dapat diambil dari HRM: {error}", 502)
    items.sort(key=lambda c: str(c.get("tanggal_mulai") or ""), reverse=True)
    return ok(items, total=len(items), id_pegawai=emp)


@bp.post("/leave")
@login_or_token_required
def create_leave():
    emp = _employee_id()
    if not emp:
        return err(NO_EMP, 422)
    try:
        body = get_json()
        jenis = req_str(body, "jenis_cuti", "Jenis cuti", 40).lower()
        if jenis not in LEAVE_TYPES:
            raise ValueError("Jenis cuti harus salah satu dari: " + ", ".join(LEAVE_TYPES))
        mulai = ls.parse_date(body.get("tanggal_mulai"), "Tanggal mulai")
        selesai = ls.parse_date(body.get("tanggal_selesai"), "Tanggal selesai")
        if selesai < mulai:
            raise ValueError("Tanggal selesai tidak boleh sebelum tanggal mulai")
        alasan = req_str(body, "alasan", "Alasan", 300)
    except ValueError as e:
        return err(str(e), 422)
    db = get_db()
    data = {"jenis_cuti": jenis, "tanggal_mulai": mulai.isoformat(), "tanggal_selesai": selesai.isoformat(),
            "alasan": alasan}
    success, res, error = submit_leave(db, emp, data)
    if not success:
        return err(f"Pengajuan cuti gagal dikirim ke HRM: {error}", 502)
    log_activity(db, "cuti", f"{current_user()['full_name']} mengajukan cuti {jenis} "
                             f"{data['tanggal_mulai']} s/d {data['tanggal_selesai']} ke HRM")
    return ok(res, "Pengajuan cuti terkirim ke HRM", 201)


# ----------------------------------------------------------------- gaji
@bp.get("/payroll")
@login_or_token_required
def payroll():
    emp = _employee_id()
    if not emp:
        return err(NO_EMP, 422)
    success, items, error = fetch_payroll(get_db(), emp)
    if not success:
        return err(f"Data gaji tidak dapat diambil dari Keuangan: {error}", 502)
    items.sort(key=lambda p: str(p.get("periode")), reverse=True)
    return ok(items, total=len(items), id_pegawai=emp)


@bp.get("/payroll/<periode>/pdf")
@login_or_token_required
def payroll_pdf(periode):
    """Slip gaji pribadi PDF dari Keuangan: GET {KEUANGAN}/v1/gaji/pdf?id_pegawai=&periode=.
    Pegawai hanya bisa mengunduh slip miliknya: id_pegawai diambil dari akun yang login, bukan dari URL."""
    emp = _employee_id()
    if not emp:
        return err(NO_EMP, 422)
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", periode):
        return err("Periode harus berformat YYYY-MM, contoh 2026-12", 400)
    path = _with_query(current_app.config["KEUANGAN_PAYSLIP_PATH"], id_pegawai=emp, periode=periode)
    content, _ctype, error = download_file(get_db(), "Keuangan", path)
    if error:
        if error.startswith("HTTP 404"):
            return err(f"Slip gaji periode {periode} belum tersedia di Keuangan. Slip dibuat setelah HRM "
                       "mengirim penggajian ke Keuangan.", 404)
        return err(f"Slip gaji tidak dapat diambil dari Keuangan: {error}", 502)
    inline = (request.args.get("lihat") or "").lower() in ("1", "true", "ya")
    return send_file(io.BytesIO(content), mimetype="application/pdf", as_attachment=not inline,
                     download_name=f"slip-gaji-{emp}-{periode}.pdf")


# ----------------------------------------------------------------- notifikasi
VISIBLE_SQL = f"""
SELECT nt.* FROM notifications nt
LEFT JOIN licenses l ON l.id = nt.ref_id
WHERE nt.user_id = ?
  AND (nt.type NOT IN ('kontrak hampir habis','kontrak kedaluwarsa')
       OR (l.id IS NOT NULL
           AND l.status = CASE nt.type WHEN 'kontrak hampir habis' THEN 'hampir habis' ELSE 'kedaluwarsa' END
           AND {ls.NO_OPEN_NEGOTIATION_SQL}))
"""


@bp.get("/notifications")
@login_or_token_required
def notifications():
    u = current_user()
    db = get_db()
    ls.refresh_statuses(db)  # status kontrak & notifikasi kontrak selalu terbaru
    if not u.get("id"):
        return ok([], total=0, belum_dibaca=0)
    data = rows(db.execute(VISIBLE_SQL + " ORDER BY nt.is_read, nt.created_at DESC, nt.id DESC LIMIT 30", (u["id"],)))
    unread = db.execute(f"SELECT COUNT(*) FROM ({VISIBLE_SQL}) WHERE is_read=0", (u["id"],)).fetchone()[0]
    return ok(data, total=len(data), belum_dibaca=unread)


@bp.post("/notifications/<int:nid>/read")
@login_or_token_required
def read_one(nid):
    db = get_db()
    cur = db.execute("UPDATE notifications SET is_read=1 WHERE id=? AND user_id=?", (nid, current_user().get("id")))
    db.commit()
    return ok(message="Notifikasi ditandai dibaca") if cur.rowcount else err("Notifikasi tidak ditemukan", 404)


@bp.post("/notifications/read-all")
@login_or_token_required
def read_all():
    db = get_db()
    db.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (current_user().get("id"),))
    db.commit()
    return ok(message="Semua notifikasi ditandai dibaca")
