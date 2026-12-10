"""
config.py — Konfigurasi aplikasi SCM Spotify.

Semua nilai sensitif (token, password, URL server kelompok lain) dibaca dari
environment variable / file .env. Tidak ada token yang ditulis di source code.
Jika token belum diisi, aplikasi membuat token acak sementara dan
menampilkannya di terminal saat start.
"""
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _bool(name, default=False):
    val = os.getenv(name)
    if val is None or val.strip() == "":
        return default
    return val.strip().lower() in ("1", "true", "yes", "y", "on")


def _str(name, default=""):
    val = os.getenv(name)
    return val.strip() if val and val.strip() else default


def _str_or_empty(name, default=""):
    """Seperti _str, tetapi nilai kosong yang ditulis eksplisit di .env tetap kosong (dipakai untuk menonaktifkan)."""
    val = os.getenv(name)
    return default if val is None else val.strip()


def _clients(name):
    """Parse 'crm:secret1,hrm:secret2' -> {'crm': 'secret1', 'hrm': 'secret2'}."""
    out = {}
    for pair in _str(name).split(","):
        cid, sep, secret = pair.strip().partition(":")
        if sep and cid.strip() and secret.strip():
            out[cid.strip()] = secret.strip()
    return out


GENERATED = {}  # nilai yang dibuat otomatis (ditampilkan saat start)


def _secret(name, length=24):
    val = _str(name)
    if not val:
        val = secrets.token_urlsafe(length)
        GENERATED[name] = val
    return val


class Config:
    PORT = int(_str("FLASK_PORT", "5000"))
    HOST = _str("FLASK_HOST", "127.0.0.1")
    DEBUG = _bool("FLASK_DEBUG", False)

    SECRET_KEY = _secret("SECRET_KEY", 32)
    SCM_API_TOKEN = _secret("SCM_API_TOKEN", 24)

    # OAuth2 client credentials untuk sistem lain yang memanggil SCM (POST /oauth/token).
    # Format: crm:secret1,hrm:secret2,keuangan:secret3
    SCM_CLIENTS = _clients("SCM_CLIENTS")
    OAUTH_TOKEN_TTL = int(_str("OAUTH_TOKEN_TTL", "3600"))

    # Akun demo (hanya dipakai saat seed / sinkronisasi akun bawaan, login membaca tabel users)
    ADMIN_USERNAME = _str("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD = _secret("ADMIN_PASSWORD", 9)
    PEGAWAI_PASSWORD = _secret("PEGAWAI_PASSWORD", 9)
    # ID pegawai HRM untuk akun bawaan admin, sinta, budi (urutan ini). Default = pegawai divisi LIS di HRM
    # kelompok besar (EMP-012 Licensing Manager, EMP-011 aktif, EMP-010 cuti); mock HRM memakai ID yang sama.
    DEMO_HRM_IDS = tuple(x.strip() for x in _str("DEMO_HRM_IDS", "EMP-012,EMP-011,EMP-010").split(","))[:3]

    DATABASE_PATH = _str("DATABASE_PATH", str(BASE_DIR / "database" / "scm.db"))

    # Ambang "hampir habis" (hari sebelum tanggal berakhir kontrak)
    LICENSE_EXPIRING_DAYS = int(_str("LICENSE_EXPIRING_DAYS", "30"))

    # Mode mock: menyalakan server tiruan CRM/HRM/Keuangan di /mock/...
    MOCK_MODE = _bool("MOCK_MODE", True)

    # URL publik SCM (isi dengan URL Ngrok saat integrasi), dipakai sebagai callback
    PUBLIC_BASE_URL = _str("PUBLIC_BASE_URL", "")

    # URL internal SCM (dipakai mock CRM/Keuangan untuk memanggil balik SCM)
    SCM_INTERNAL_URL = _str("SCM_INTERNAL_URL", f"http://127.0.0.1:{PORT}")

    _mock_root = f"http://127.0.0.1:{PORT}/mock"

    # --- Sistem Keuangan ---
    KEUANGAN_BASE_URL = _str("KEUANGAN_BASE_URL", f"{_mock_root}/keuangan" if MOCK_MODE else "")
    KEUANGAN_API_TOKEN = _str("KEUANGAN_API_TOKEN", "")
    KEUANGAN_ROYALTY_PATH = _str("KEUANGAN_ROYALTY_PATH", "/v1/royalti")
    KEUANGAN_LICENSE_PATH = _str("KEUANGAN_LICENSE_PATH", "/v1/pembelian-lisensi")
    KEUANGAN_PAYROLL_PATH = _str("KEUANGAN_PAYROLL_PATH", "/v1/gaji")
    # Slip gaji pribadi PDF (Gaji Saya): GET {path}?id_pegawai=&periode=
    KEUANGAN_PAYSLIP_PATH = _str("KEUANGAN_PAYSLIP_PATH", "/v1/gaji/pdf")
    KEUANGAN_HEALTH_PATH = _str("KEUANGAN_HEALTH_PATH", "/v1/health")
    KEUANGAN_CLIENT_ID = _str("KEUANGAN_CLIENT_ID", "scm")
    KEUANGAN_CLIENT_SECRET = _str("KEUANGAN_CLIENT_SECRET", "")
    KEUANGAN_TOKEN_PATH = _str("KEUANGAN_TOKEN_PATH", "/oauth/token")

    # --- Sistem HRM ---
    HRM_BASE_URL = _str("HRM_BASE_URL", f"{_mock_root}/hrm" if MOCK_MODE else "")
    HRM_API_TOKEN = _str("HRM_API_TOKEN", "")
    HRM_CLIENT_ID = _str("HRM_CLIENT_ID", "scm")
    HRM_CLIENT_SECRET = _str("HRM_CLIENT_SECRET", "")
    HRM_TOKEN_PATH = _str("HRM_TOKEN_PATH", "/oauth/token")
    HRM_EMPLOYEE_PATH = _str("HRM_EMPLOYEE_PATH", "/v1/karyawan")
    HRM_LEAVE_PATH = _str("HRM_LEAVE_PATH", "/v1/cuti")
    # Tugas negosiasi di HRM (POST /v1/tugas): HRM memilih pengerja & menghitung KPI.
    # Kosongkan untuk menonaktifkan (Manager SCM memilih pegawai sendiri).
    HRM_TASK_PATH = _str_or_empty("HRM_TASK_PATH", "/v1/tugas")
    # Endpoint HRM untuk memajukan status tugas ({id} = tugas_id). Kosong = tidak dikirim.
    HRM_TASK_STATUS_PATH = _str_or_empty("HRM_TASK_STATUS_PATH", "/v1/tugas/{id}/status")
    HRM_HEALTH_PATH = _str("HRM_HEALTH_PATH", "/v1/health")
    HRM_DIVISION = _str("HRM_DIVISION", "LIS")      # ?divisi= saat mengambil pegawai; LIS = Lisensi Konten di HRM

    # --- Sistem CRM (CRM memanggil SCM; SCM membaca data permintaan lisensi dari CRM) ---
    CRM_BASE_URL = _str("CRM_BASE_URL", f"{_mock_root}/crm" if MOCK_MODE else "")
    CRM_API_TOKEN = _str("CRM_API_TOKEN", "")
    CRM_CLIENT_ID = _str("CRM_CLIENT_ID", "scm")
    CRM_CLIENT_SECRET = _str("CRM_CLIENT_SECRET", "")
    CRM_TOKEN_PATH = _str("CRM_TOKEN_PATH", "/oauth/token")
    # Kosongkan (CRM_DEMAND_PATH=) untuk menonaktifkan panel permintaan lisensi tanpa error
    CRM_DEMAND_PATH = _str_or_empty("CRM_DEMAND_PATH", "/v1/permintaan-lisensi")
    CRM_HEALTH_PATH = _str("CRM_HEALTH_PATH", "/v1/health")

    HTTP_TIMEOUT = float(_str("HTTP_TIMEOUT", "10"))
    CURRENCY = "IDR"
