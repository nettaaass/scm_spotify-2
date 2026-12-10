"""
database/seed.py — Data awal (seed) SCM Spotify.

Tanggal kontrak dibuat RELATIF terhadap hari ini supaya status demo selalu sesuai:
  LIC-003 -> hampir habis (berakhir 15 hari lagi), SENGAJA tanpa negosiasi agar
             muncul sebagai notifikasi lalu Manager membuat negosiasinya saat demo
  LIC-005 -> kedaluwarsa (berakhir 10 hari lalu), punya contoh negosiasi 'gagal'
Akun login:
  USR-001 Manager  (ADMIN_USERNAME / ADMIN_PASSWORD, HRM EMP-012 Jihan Maharani, Licensing Manager)
  USR-002 Pegawai  sinta (PEGAWAI_PASSWORD, HRM EMP-011 Dimas Pratama, aktif)
  USR-003 Pegawai  budi  (PEGAWAI_PASSWORD, HRM EMP-010 Kartika Dewi, berstatus cuti di HRM)
  ID HRM bisa diganti lewat .env DEMO_HRM_IDS.
Semua nama pemasok/lagu/artis/pegawai adalah fiktif untuk keperluan simulasi.

Jalankan manual (opsional):  python -m database.seed   (menghapus & mengisi ulang data)
"""
from datetime import date, timedelta

from werkzeug.security import generate_password_hash

SUPPLIERS = [
    # id, name, address, bank, account_number, holder, email, status
    ("LBL-001", "Nusantara Records", "Jl. Kemang Raya No. 12, Jakarta Selatan", "BCA", "1234567890",
     "PT Nusantara Records", "finance@nusantararecords.example", "aktif"),
    ("LBL-002", "Arunika Musik Distribusi", "Jl. Braga No. 45, Bandung", "Mandiri", "1400012345678",
     "PT Arunika Musik", "billing@arunika.example", "aktif"),
    ("LBL-003", "Sora Sound Label", "Jl. Malioboro No. 7, Yogyakarta", "BNI", "0987654321",
     "CV Sora Sound", "admin@sorasound.example", "aktif"),
    ("LBL-004", "Kopi Senja Records", "Jl. Tunjungan No. 88, Surabaya", "BRI", "002101000123456",
     "PT Kopi Senja Kreatif", "royalty@kopisenja.example", "aktif"),
    ("LBL-005", "Lautan Biru Distribution", "Jl. Gajah Mada No. 3, Denpasar", "CIMB Niaga", "800123456700",
     "PT Lautan Biru Digital", "ops@lautanbiru.example", "aktif"),
]

SONGS = [
    # id, title, artist, supplier, album, genre, duration_sec, year, isrc
    ("TRK-0001", "Langit Jingga", "Raka Pratama", "LBL-001", "Senja di Kota", "Pop", 214, 2024, "IDNR02400001"),
    ("TRK-0002", "Kopi Pagi", "Raka Pratama", "LBL-001", "Senja di Kota", "Pop", 198, 2024, "IDNR02400002"),
    ("TRK-0003", "Rindu Ombak", "Nadia Kirana", "LBL-001", "Pesisir", "Akustik", 241, 2023, "IDNR02300003"),
    ("TRK-0004", "Jalan Pulang", "The Lentera", "LBL-001", "Lentera", "Indie", 232, 2025, "IDNR02500004"),
    ("TRK-0005", "Hujan Bulan Juni", "Sekar Ayu", "LBL-002", "Musim", "Ballad", 260, 2022, "IDAR02200005"),
    ("TRK-0006", "Neon Jakarta", "DJ Arka", "LBL-002", "Neon", "EDM", 187, 2025, "IDAR02500006"),
    ("TRK-0007", "Satu Langkah", "Sekar Ayu", "LBL-002", "Musim", "Pop", 205, 2023, "IDAR02300007"),
    ("TRK-0008", "Malam Minggu", "Band Sore Hari", "LBL-002", "Akhir Pekan", "Rock", 223, 2024, "IDAR02400008"),
    ("TRK-0009", "Cahaya Timur", "Bima Sakti", "LBL-003", "Fajar", "Pop", 219, 2024, "IDSS02400009"),
    ("TRK-0010", "Pelangi Kecil", "Bima Sakti", "LBL-003", "Fajar", "Pop", 201, 2024, "IDSS02400010"),
    ("TRK-0011", "Gema Gunung", "Rinjani Folk", "LBL-003", "Tanah Air", "Folk", 276, 2021, "IDSS02100011"),
    ("TRK-0012", "Kereta Malam", "Rinjani Folk", "LBL-003", "Tanah Air", "Folk", 254, 2022, "IDSS02200012"),
    ("TRK-0013", "Secangkir Cerita", "Laras Dewi", "LBL-004", "Cerita", "Jazz", 288, 2023, "IDKS02300013"),
    ("TRK-0014", "Senandung Senja", "Laras Dewi", "LBL-004", "Cerita", "Jazz", 265, 2024, "IDKS02400014"),
    ("TRK-0015", "Arah Angin", "Kompas Utara", "LBL-004", "Mata Angin", "Indie", 210, 2025, "IDKS02500015"),
    ("TRK-0016", "Tanpa Nama", "Kompas Utara", "LBL-004", "Mata Angin", "Indie", 199, 2025, "IDKS02500016"),
    ("TRK-0017", "Biru Samudra", "Dewa Laut", "LBL-005", "Samudra", "Pop", 230, 2023, "IDLB02300017"),
    ("TRK-0018", "Pasir Putih", "Dewa Laut", "LBL-005", "Samudra", "Reggae", 244, 2023, "IDLB02300018"),
    ("TRK-0019", "Karang", "Putri Bahari", "LBL-005", "Terumbu", "R&B", 216, 2024, "IDLB02400019"),
    ("TRK-0020", "Mercusuar", "Putri Bahari", "LBL-005", "Terumbu", "R&B", 227, 2024, "IDLB02400020"),
]


def _licenses(t):
    d = lambda n: (t + timedelta(days=n)).isoformat()
    return [
        # id, supplier, song, start, end, territories, rate, notes
        ("LIC-001", "LBL-001", None, d(-365), d(365), "ID,MY,SG", 50, "Kontrak blanket seluruh katalog"),
        ("LIC-002", "LBL-002", None, d(-180), d(200), "ID", 45, "Kontrak blanket Indonesia"),
        ("LIC-003", "LBL-003", None, d(-350), d(15), "ID", 55, "Perlu perpanjangan"),
        ("LIC-004", "LBL-004", None, d(-90), d(300), "ID,MY,SG,TH,PH", 40, "Kontrak regional ASEAN"),
        ("LIC-005", "LBL-005", None, d(-375), d(-10), "ID", 60, "Kontrak Indonesia sudah berakhir"),
        ("LIC-006", "LBL-005", None, d(-60), d(150), "MY,SG", 52, "Kontrak Malaysia & Singapura"),
        ("LIC-007", "LBL-002", "TRK-0006", d(-30), d(335), "ID,MY,SG", 70, "Kontrak khusus lagu hit"),
    ]


def _users(config):
    """(id, username, password, full_name, role, hrm_employee_id)"""
    cfg = config or {}
    admin_user = cfg.get("ADMIN_USERNAME") or "admin"
    admin_pw = cfg.get("ADMIN_PASSWORD") or "admin"
    staff_pw = cfg.get("PEGAWAI_PASSWORD") or "pegawai"
    given, default = list(cfg.get("DEMO_HRM_IDS") or ()), ("EMP-012", "EMP-011", "EMP-010")
    emp = [given[i] if i < len(given) and given[i] else default[i] for i in range(3)]
    return [
        ("USR-001", admin_user, admin_pw, "Jihan Maharani", "manager", emp[0]),
        ("USR-002", "sinta", staff_pw, "Dimas Pratama", "pegawai", emp[1]),
        ("USR-003", "budi", staff_pw, "Kartika Dewi", "pegawai", emp[2]),
    ]


def seed_users(conn, config=None):
    conn.executemany(
        "INSERT OR IGNORE INTO users (id,username,password_hash,full_name,role,hrm_employee_id) VALUES (?,?,?,?,?,?)",
        [(uid, un, generate_password_hash(pw), name, role, emp)
         for (uid, un, pw, name, role, emp) in _users(config)])


def sync_demo_accounts(conn, config):
    """Pastikan akun bawaan ada dan username/password/nama/ID HRM-nya sesuai .env & seed (dipanggil saat start)."""
    seed_users(conn, config)
    users = _users(config)
    # Kosongkan dulu agar pertukaran ID antar-akun tidak bentrok dengan UNIQUE(hrm_employee_id)
    conn.executemany("UPDATE users SET hrm_employee_id=NULL WHERE id=?", [(u[0],) for u in users])
    for (uid, un, pw, name, _role, emp) in users:
        conn.execute("UPDATE users SET full_name=? WHERE id=?", (name, uid))
        conn.execute("UPDATE users SET hrm_employee_id=? WHERE id=? "
                     "AND NOT EXISTS (SELECT 1 FROM users WHERE hrm_employee_id=? AND id<>?)",
                     (emp, uid, emp, uid))
        conn.execute("UPDATE users SET username=?, password_hash=?, updated_at=datetime('now','localtime') "
                     "WHERE id=? AND NOT EXISTS (SELECT 1 FROM users WHERE username=? AND id<>?)",
                     (un, generate_password_hash(pw), uid, un, uid))
    conn.commit()


def _prev_month(t):
    first = t.replace(day=1)
    return (first - timedelta(days=1)).strftime("%Y-%m")


def seed(conn, config=None):
    from services.license_service import compute_status
    from services.royalty_service import calculate

    threshold = config.get("LICENSE_EXPIRING_DAYS", 30) if config else 30
    t = date.today()

    conn.executemany(
        "INSERT INTO suppliers (id,name,address,bank_name,account_number,account_holder,contact_email,status) "
        "VALUES (?,?,?,?,?,?,?,?)", SUPPLIERS)
    conn.executemany(
        "INSERT INTO songs (id,title,artist,supplier_id,album,genre,duration_sec,release_year,isrc) "
        "VALUES (?,?,?,?,?,?,?,?,?)", SONGS)
    lic_rows = []
    for (lid, sup, song, s, e, terr, rate, notes) in _licenses(t):
        st = compute_status(date.fromisoformat(s), date.fromisoformat(e), t, threshold)
        lic_rows.append((lid, sup, song, s, e, terr, rate, st, notes))
    conn.executemany(
        "INSERT INTO licenses (id,supplier_id,song_id,start_date,end_date,territories,royalty_rate,status,notes) "
        "VALUES (?,?,?,?,?,?,?,?,?)", lic_rows)

    # Contoh rekap pemutaran bulan lalu + royalti (dihitung dengan rumus yang sama)
    period = _prev_month(t)
    rates = {r[0]: r[6] for r in _licenses(t)}
    demo = [
        # song, supplier, license, country, plays, status, finance_ref, payment_ref
        ("TRK-0001", "LBL-001", "LIC-001", "ID", 10000, "belum diajukan", None, None),
        ("TRK-0006", "LBL-002", "LIC-007", "ID", 8000, "belum diajukan", None, None),
        ("TRK-0013", "LBL-004", "LIC-004", "MY", 3000, "diajukan", "FIN-DEMO-001", None),
        ("TRK-0009", "LBL-003", "LIC-003", "ID", 5000, "dibayar", "FIN-DEMO-000", "PAY-DEMO-000"),
    ]
    for i, (song, sup, lic, ctry, plays, status, fref, pref) in enumerate(demo, start=1):
        cur = conn.execute(
            "INSERT INTO playback_records (period,song_id,country,play_count,source,batch_ref) VALUES (?,?,?,?,?,?)",
            (period, song, ctry, plays, "CRM", "SEED"))
        conn.execute(
            """INSERT INTO royalties (id,playback_id,period,song_id,supplier_id,license_id,country,play_count,rate,amount,
                   payment_status,finance_ref,payment_ref,submitted_at,paid_at,submit_attempts)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (f"ROY-{i:04d}", cur.lastrowid, period, song, sup, lic, ctry, plays, rates[lic],
             calculate(plays, rates[lic]), status, fref, pref,
             None if status == "belum diajukan" else t.isoformat() + " 09:00:00",
             t.isoformat() + " 10:00:00" if status == "dibayar" else None,
             0 if status == "belum diajukan" else 1))

    seed_users(conn, config)

    # Contoh negosiasi perpanjangan LIC-005 yang gagal (agar halaman Negosiasi tidak kosong).
    # LIC-003 sengaja TIDAK diberi negosiasi.
    d = lambda n: (t + timedelta(days=n)).isoformat()
    conn.execute(
        """INSERT INTO negotiations (id,type,license_id,supplier_id,song_id,assigned_by,assigned_to,due_date,status,
               result_notes,started_at,submitted_at,decided_at,created_at,updated_at)
           VALUES ('NEG-0001','perpanjangan','LIC-005','LBL-005',NULL,'USR-001','USR-002',?,'gagal',?,?,?,?,?,?)""",
        (d(-12), "Pemasok meminta kenaikan tarif 40% dan tidak bersedia memperpanjang dengan tarif lama",
         d(-25) + " 10:00:00", d(-14) + " 15:00:00", d(-14) + " 15:00:00", d(-28) + " 09:00:00",
         d(-14) + " 15:00:00"))

    conn.execute("INSERT INTO activities (category, message) VALUES ('sistem', 'Database dibuat dan data awal dimuat')")
    conn.commit()

    from services.license_service import sync_contract_notifications
    sync_contract_notifications(conn)


if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from config import Config
    from database.db import connect, reset_demo

    c = connect(Config.DATABASE_PATH)
    reset_demo(c, {k: getattr(Config, k) for k in
                   ("LICENSE_EXPIRING_DAYS", "ADMIN_USERNAME", "ADMIN_PASSWORD", "PEGAWAI_PASSWORD")})
    c.close()
    print("Seed selesai:", Config.DATABASE_PATH)
