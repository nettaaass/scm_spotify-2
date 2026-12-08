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

    # Akun demo (hanya dipakai saat seed / sinkronisasi akun bawaan, login membaca tabel users)
    ADMIN_USERNAME = _str("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD = _secret("ADMIN_PASSWORD", 9)
    PEGAWAI_PASSWORD = _secret("PEGAWAI_PASSWORD", 9)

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
    KEUANGAN_HEALTH_PATH = _str("KEUANGAN_HEALTH_PATH", "/health")

    # --- Sistem HRM ---
    HRM_BASE_URL = _str("HRM_BASE_URL", f"{_mock_root}/hrm" if MOCK_MODE else "")
    HRM_API_TOKEN = _str("HRM_API_TOKEN", "")
    HRM_EMPLOYEE_PATH = _str("HRM_EMPLOYEE_PATH", "/v1/pegawai")
    HRM_LEAVE_PATH = _str("HRM_LEAVE_PATH", "/v1/cuti")
    HRM_HEALTH_PATH = _str("HRM_HEALTH_PATH", "/health")
    HRM_DIVISION = _str("HRM_DIVISION", "SCM")      # nilai parameter ?divisi= saat mengambil daftar pegawai

    # --- Sistem CRM (CRM memanggil SCM; SCM membaca data permintaan lisensi dari CRM) ---
    CRM_BASE_URL = _str("CRM_BASE_URL", f"{_mock_root}/crm" if MOCK_MODE else "")
    CRM_API_TOKEN = _str("CRM_API_TOKEN", "")
    CRM_DEMAND_PATH = _str("CRM_DEMAND_PATH", "/v1/permintaan-lisensi")
    CRM_HEALTH_PATH = _str("CRM_HEALTH_PATH", "/health")

    HTTP_TIMEOUT = float(_str("HTTP_TIMEOUT", "10"))
    CURRENCY = "IDR"
