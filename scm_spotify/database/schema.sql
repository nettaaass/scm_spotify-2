-- schema.sql — Struktur database SCM Spotify (SQLite)
-- Dijalankan otomatis oleh database/db.py saat aplikasi pertama kali start.

PRAGMA foreign_keys = ON;

-- 1. Pemasok konten (label musik / distributor)
CREATE TABLE IF NOT EXISTS suppliers (
    id              TEXT PRIMARY KEY,                 -- contoh: LBL-001
    name            TEXT NOT NULL,
    address         TEXT NOT NULL,
    bank_name       TEXT NOT NULL,
    account_number  TEXT NOT NULL,
    account_holder  TEXT NOT NULL,
    contact_email   TEXT,
    status          TEXT NOT NULL DEFAULT 'aktif' CHECK (status IN ('aktif','nonaktif')),
    created_at      TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_suppliers_name ON suppliers (lower(name));

-- 2. Katalog lagu
CREATE TABLE IF NOT EXISTS songs (
    id            TEXT PRIMARY KEY,                   -- contoh: TRK-0001
    title         TEXT NOT NULL,
    artist        TEXT NOT NULL,
    supplier_id   TEXT NOT NULL REFERENCES suppliers(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    album         TEXT,
    genre         TEXT,
    duration_sec  INTEGER CHECK (duration_sec IS NULL OR duration_sec > 0),
    release_year  INTEGER CHECK (release_year IS NULL OR release_year BETWEEN 1900 AND 2100),
    isrc          TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at    TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_songs_title_artist ON songs (lower(title), lower(artist));
CREATE UNIQUE INDEX IF NOT EXISTS ux_songs_isrc ON songs (isrc) WHERE isrc IS NOT NULL AND isrc <> '';
CREATE INDEX IF NOT EXISTS ix_songs_supplier ON songs (supplier_id);

-- 3. Kontrak lisensi
--    song_id NULL  = kontrak berlaku untuk SEMUA lagu milik pemasok (blanket)
--    song_id terisi = kontrak khusus satu lagu (diprioritaskan daripada blanket)
--    territories   = kode negara ISO-2 dipisah koma, contoh "ID,MY,SG"; "WW" = seluruh dunia
CREATE TABLE IF NOT EXISTS licenses (
    id            TEXT PRIMARY KEY,                   -- contoh: LIC-001
    supplier_id   TEXT NOT NULL REFERENCES suppliers(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    song_id       TEXT REFERENCES songs(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    start_date    TEXT NOT NULL,
    end_date      TEXT NOT NULL,
    territories   TEXT NOT NULL,
    royalty_rate  REAL NOT NULL CHECK (royalty_rate > 0),
    status        TEXT NOT NULL DEFAULT 'aktif'
                  CHECK (status IN ('aktif','hampir habis','kedaluwarsa','belum berlaku')),
    notes         TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at    TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    CHECK (date(end_date) > date(start_date))
);
CREATE INDEX IF NOT EXISTS ix_licenses_supplier ON licenses (supplier_id);

-- 4. Rekap pemutaran dari CRM
CREATE TABLE IF NOT EXISTS playback_records (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    period       TEXT NOT NULL,                       -- format YYYY-MM
    song_id      TEXT NOT NULL REFERENCES songs(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    country      TEXT NOT NULL,
    play_count   INTEGER NOT NULL CHECK (play_count > 0),
    source       TEXT NOT NULL DEFAULT 'CRM',
    batch_ref    TEXT,
    received_at  TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    UNIQUE (period, song_id, country)                 -- cegah rekap ganda
);

-- 5. Hasil perhitungan royalti
CREATE TABLE IF NOT EXISTS royalties (
    id              TEXT PRIMARY KEY,                 -- contoh: ROY-0001
    playback_id     INTEGER NOT NULL UNIQUE REFERENCES playback_records(id) ON DELETE CASCADE,
    period          TEXT NOT NULL,
    song_id         TEXT NOT NULL REFERENCES songs(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    supplier_id     TEXT NOT NULL REFERENCES suppliers(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    license_id      TEXT NOT NULL REFERENCES licenses(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    country         TEXT NOT NULL,
    play_count      INTEGER NOT NULL CHECK (play_count > 0),
    rate            REAL NOT NULL CHECK (rate > 0),
    amount          REAL NOT NULL CHECK (amount >= 0),
    payment_status  TEXT NOT NULL DEFAULT 'belum diajukan'
                    CHECK (payment_status IN ('belum diajukan','gagal kirim','diajukan','diproses','dibayar','ditolak')),
    finance_ref     TEXT,
    payment_ref     TEXT,
    submitted_at    TEXT,
    paid_at         TEXT,
    submit_attempts INTEGER NOT NULL DEFAULT 0,
    last_error      TEXT,
    notes           TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS ix_royalties_period ON royalties (period);

-- 6. Log komunikasi API
CREATE TABLE IF NOT EXISTS api_logs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at   TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    direction    TEXT NOT NULL CHECK (direction IN ('MASUK','KELUAR')),
    sender       TEXT NOT NULL,
    receiver     TEXT NOT NULL,
    endpoint     TEXT NOT NULL,
    method       TEXT NOT NULL,
    status_code  INTEGER,
    message      TEXT,
    duration_ms  INTEGER
);
CREATE INDEX IF NOT EXISTS ix_api_logs_created ON api_logs (created_at);

-- 7. Aktivitas pengguna di dashboard (untuk panel "Aktivitas terbaru")
CREATE TABLE IF NOT EXISTS activities (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    category    TEXT NOT NULL,
    message     TEXT NOT NULL
);

-- 8. Akun login dashboard (Manager & Pegawai SCM)
CREATE TABLE IF NOT EXISTS users (
    id               TEXT PRIMARY KEY,                -- contoh: USR-001
    username         TEXT NOT NULL UNIQUE,
    password_hash    TEXT NOT NULL,                   -- werkzeug.security.generate_password_hash
    full_name        TEXT NOT NULL,
    role             TEXT NOT NULL CHECK (role IN ('manager','pegawai')),
    hrm_employee_id  TEXT UNIQUE,                     -- ID pegawai di HRM, contoh EMP-001
    active           INTEGER NOT NULL DEFAULT 1,
    created_at       TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at       TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

-- 9. Negosiasi kontrak lisensi (perpanjangan kontrak lama / pembelian lisensi baru)
CREATE TABLE IF NOT EXISTS negotiations (
    id                   TEXT PRIMARY KEY,            -- contoh: NEG-0001
    type                 TEXT NOT NULL CHECK (type IN ('perpanjangan','pembelian baru')),
    license_id           TEXT REFERENCES licenses(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    supplier_id          TEXT NOT NULL REFERENCES suppliers(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    song_id              TEXT REFERENCES songs(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    assigned_by          TEXT NOT NULL REFERENCES users(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    assigned_to          TEXT NOT NULL REFERENCES users(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    due_date             TEXT NOT NULL,
    status               TEXT NOT NULL DEFAULT 'ditugaskan'
                         CHECK (status IN ('ditugaskan','berlangsung','menunggu persetujuan','berhasil','gagal','dibatalkan')),
    proposed_start_date  TEXT,
    proposed_end_date    TEXT,
    proposed_territories TEXT,
    proposed_rate        REAL,
    license_fee          REAL NOT NULL DEFAULT 0 CHECK (license_fee >= 0),
    result_notes         TEXT,
    result_license_id    TEXT REFERENCES licenses(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    started_at           TEXT,
    submitted_at         TEXT,
    decided_at           TEXT,
    hrm_task_id          TEXT,                        -- tugas di HRM (POST /v1/tugas), contoh TSK-0005
    hrm_task_employee_id TEXT,                        -- karyawan yang dipilih HRM untuk tugas itu
    hrm_task_error       TEXT,                        -- error terakhir saat sinkron dengan HRM
    created_at           TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at           TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    CHECK (type = 'pembelian baru' OR license_id IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS ix_negotiations_license ON negotiations (license_id);
CREATE INDEX IF NOT EXISTS ix_negotiations_assigned ON negotiations (assigned_to);

-- 10. Tagihan pembelian lisensi ke Keuangan (alur status sama dengan royalties)
CREATE TABLE IF NOT EXISTS license_purchases (
    id              TEXT PRIMARY KEY,                 -- contoh: BLI-0001
    negotiation_id  TEXT NOT NULL UNIQUE REFERENCES negotiations(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    license_id      TEXT NOT NULL REFERENCES licenses(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    supplier_id     TEXT NOT NULL REFERENCES suppliers(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    amount          REAL NOT NULL CHECK (amount > 0),
    payment_status  TEXT NOT NULL DEFAULT 'belum diajukan'
                    CHECK (payment_status IN ('belum diajukan','gagal kirim','diajukan','diproses','dibayar','ditolak')),
    finance_ref     TEXT,
    payment_ref     TEXT,
    submitted_at    TEXT,
    paid_at         TEXT,
    submit_attempts INTEGER NOT NULL DEFAULT 0,
    last_error      TEXT,
    notes           TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

-- 11. Notifikasi dashboard per pengguna
CREATE TABLE IF NOT EXISTS notifications (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    type        TEXT NOT NULL CHECK (type IN ('kontrak hampir habis','kontrak kedaluwarsa','tugas negosiasi','hasil negosiasi','info')),
    ref_id      TEXT,
    message     TEXT NOT NULL,
    is_read     INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_notifications_once ON notifications (user_id, type, ref_id);
