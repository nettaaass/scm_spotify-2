"""
database/db.py — Koneksi SQLite, pembuatan tabel otomatis, dan reset data demo.
"""
import sqlite3
from pathlib import Path

from flask import current_app, g

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def connect(path):
    conn = sqlite3.connect(path, detect_types=0, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE_PATH"])
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def rows(cursor_or_list):
    return [dict(r) for r in cursor_or_list]


def one(row):
    return dict(row) if row else None


def next_id(db, table, prefix, width):
    """Membuat ID berikutnya, contoh next_id(db,'suppliers','LBL-',3) -> LBL-006."""
    cur = db.execute(
        f"SELECT id FROM {table} WHERE id LIKE ? ORDER BY length(id) DESC, id DESC LIMIT 1",
        (prefix + "%",),
    ).fetchone()
    n = 0
    if cur:
        try:
            n = int(cur["id"][len(prefix):])
        except ValueError:
            n = db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    return f"{prefix}{n + 1:0{width}d}"


def create_schema(conn):
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.commit()


def migrate(conn):
    """Tambah kolom baru ke database lama tanpa menghapus data."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(negotiations)")}
    for name in ("hrm_task_id", "hrm_task_employee_id", "hrm_task_error"):
        if name not in cols:
            conn.execute(f"ALTER TABLE negotiations ADD COLUMN {name} TEXT")
    conn.commit()


def is_empty(conn):
    return conn.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0] == 0


def init_app(app):
    """Membuat file database + tabel + seed otomatis jika belum ada.

    Database lama (sebelum ada tabel users) tetap dipakai: tabel baru dibuat dan
    akun demo ditambahkan. Password akun bawaan disinkronkan dengan .env setiap start.
    """
    from database.seed import seed, sync_demo_accounts
    from services.license_service import refresh_statuses

    Path(app.config["DATABASE_PATH"]).parent.mkdir(parents=True, exist_ok=True)
    conn = connect(app.config["DATABASE_PATH"])
    try:
        create_schema(conn)
        migrate(conn)
        if is_empty(conn):
            seed(conn, app.config)
            print(" * Database baru dibuat dan diisi data awal (seed).")
        else:
            sync_demo_accounts(conn, app.config)
        with app.app_context():
            refresh_statuses(conn)  # hitung ulang status kontrak + buat notifikasi kontrak
    finally:
        conn.close()
    app.teardown_appcontext(close_db)


def reset_demo(conn, config):
    """Hapus seluruh tabel lalu isi ulang seed (dipakai tombol Reset Demo)."""
    from database.seed import seed

    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    conn.execute("PRAGMA foreign_keys = OFF")
    for t in tables:
        conn.execute(f'DROP TABLE IF EXISTS "{t}"')
    conn.commit()
    conn.execute("PRAGMA foreign_keys = ON")
    create_schema(conn)
    seed(conn, config)
