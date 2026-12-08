# Analisis Kebutuhan & Rancangan Database

## 1. Ruang lingkup SCM
SCM adalah bagian Spotify yang mengurus **pihak penyedia lagu** dan **hak penggunaan lagu**: data pemasok,
lagu, kontrak lisensi, wilayah yang diizinkan, tarif royalti, status pembayaran royalti, serta **negosiasi
kontrak** (perpanjangan / pembelian lisensi baru) yang dikerjakan sendiri oleh pegawai SCM.

### Aktor
| Aktor | Kebutuhan |
|---|---|
| Manager SCM | Kelola pemasok, katalog, kontrak; ajukan royalti & pembelian lisensi ke Keuangan; buat, setujui, tolak, batalkan negosiasi; terima notifikasi kontrak |
| Pegawai SCM | Lihat data; mengerjakan negosiasi yang ditugaskan (mulai, kirim hasil); ajukan cuti; lihat gaji |
| Sistem CRM | Ambil katalog, cek ketersediaan per negara, kirim rekap pemutaran; (opsional) menyediakan data permintaan lisensi |
| Sistem Keuangan | Terima tagihan royalti & pembelian lisensi, ambil data pemasok/rekening, kirim status pembayaran, menyediakan data gaji |
| Sistem HRM | Menyediakan daftar pegawai divisi SCM + status cuti, menerima & memutuskan pengajuan cuti |

### Kebutuhan fungsional → implementasi
| Kebutuhan | Implementasi |
|---|---|
| CRUD pemasok, lagu, kontrak | `routes/suppliers.py`, `songs.py`, `licenses.py` |
| Cari & filter lagu (pemasok, negara) | `GET /api/songs?q=&supplier_id=&negara=&tersedia=` |
| Ketersediaan lagu per negara | `services/license_service.check_availability()` |
| Login & hak akses per peran | tabel `users`, `routes/common.current_user()` / `require_role()` |
| Status kontrak otomatis + notifikasi | `license_service.refresh_statuses()` → `sync_contract_notifications()`, lonceng di header |
| Negosiasi kontrak (alur status, persetujuan) | `services/negotiation_service.py`, `routes/negotiations.py` |
| Cek pegawai cuti sebelum ditugaskan | `negotiation_service._check_not_on_leave()` → `integration_service.fetch_employees()` |
| Royalti dari rekap CRM | `services/royalty_service.process_recap()` |
| Pengajuan royalti / pembelian lisensi ke Keuangan + kirim ulang | `integration_service.submit_billing()` (satu fungsi untuk keduanya) |
| Cuti (HRM) & gaji (Keuangan), tanpa disimpan di SCM | `routes/hr.py`, `integration_service.submit_leave()/fetch_leave()/fetch_payroll()` |
| Log API | tabel `api_logs`, hook `after_request` di `app.py`, `call_external()` |

### Kebutuhan non-fungsional
Token API, login dashboard dengan password ter-hash (`werkzeug.security`), hak akses per peran, validasi input,
pencegahan duplikat, penanganan error JSON konsisten, konfigurasi via environment variable, database tidak
diekspos, responsif, dapat dijalankan di macOS/Windows.

---

## 2. Aturan bisnis

**Status kontrak** (dihitung ulang setiap kali data kontrak dibaca, berdasarkan tanggal hari ini):

| Kondisi | Status |
|---|---|
| hari ini < tanggal mulai | belum berlaku |
| hari ini > tanggal berakhir | kedaluwarsa |
| sisa hari ≤ `LICENSE_EXPIRING_DAYS` (default 30) | hampir habis |
| selain itu | aktif |

**Ketersediaan lagu** di negara X pada tanggal T: pemasok lagu **aktif** DAN ada kontrak milik pemasok itu
(khusus lagu tersebut atau blanket `song_id = NULL`) yang berlaku pada T dan wilayahnya memuat X atau `WW`.

**Royalti**: `Royalti = Jumlah Pemutaran × Tarif Royalti per Pemutaran`. Tarif diambil dari kontrak pemasok lagu
yang wilayahnya memuat negara pemutaran dan masa berlakunya beririsan dengan bulan periode. Jika ada lebih dari
satu, kontrak khusus lagu menang atas blanket, lalu kontrak dengan tanggal mulai terbaru.

**Pencegahan duplikat**: nama pemasok unik; judul+artis unik; ISRC unik; rekap unik per (periode, lagu, negara);
kontrak baru ditolak jika pemasok & cakupan lagu sama, tanggal beririsan, dan wilayah beririsan; satu kontrak hanya
boleh punya satu negosiasi aktif; satu negosiasi menghasilkan paling banyak satu tagihan pembelian lisensi;
notifikasi unik per (pengguna, jenis, referensi).

**Notifikasi kontrak**: setiap kali status kontrak dihitung ulang (start aplikasi, buka Dashboard/Kontrak/lonceng,
reset demo), kontrak `hampir habis` / `kedaluwarsa` yang **tidak** punya negosiasi berstatus selain
`gagal`/`dibatalkan` menghasilkan notifikasi untuk setiap Manager aktif.

**Negosiasi**:

```mermaid
stateDiagram-v2
    [*] --> ditugaskan : Manager buat (pegawai tidak cuti di HRM)
    ditugaskan --> berlangsung : Pegawai mulai
    berlangsung --> menunggu_persetujuan : Pegawai kirim hasil sepakat
    berlangsung --> gagal : Pegawai kirim hasil gagal
    menunggu_persetujuan --> berhasil : Manager setujui
    menunggu_persetujuan --> berlangsung : Manager tolak
    ditugaskan --> dibatalkan : Manager batalkan
    berlangsung --> dibatalkan : Manager batalkan
    berhasil --> [*]
    gagal --> [*]
    dibatalkan --> [*]
```

Saat disetujui (satu transaksi): kontrak **baru** dibuat dengan validasi kontrak biasa (kontrak lama tidak diubah;
perpanjangan default mulai sehari setelah kontrak lama berakhir, pemasok & cakupan lagu sama), lalu jika
`license_fee > 0` dibuat tagihan `license_purchases` berstatus `belum diajukan` yang alur pembayarannya sama
dengan royalti.

---

## 3. ERD

```mermaid
erDiagram
    suppliers ||--o{ songs : "memasok"
    suppliers ||--o{ licenses : "memiliki"
    songs ||--o{ licenses : "kontrak khusus (opsional)"
    songs ||--o{ playback_records : "diputar"
    playback_records ||--|| royalties : "menghasilkan"
    licenses ||--o{ royalties : "tarif dari"
    suppliers ||--o{ royalties : "dibayar ke"
    users ||--o{ negotiations : "menugaskan (assigned_by)"
    users ||--o{ negotiations : "mengerjakan (assigned_to)"
    licenses ||--o{ negotiations : "diperpanjang (license_id)"
    suppliers ||--o{ negotiations : "dengan pemasok"
    songs ||--o{ negotiations : "cakupan lagu (opsional)"
    negotiations |o--o| licenses : "menghasilkan (result_license_id)"
    negotiations ||--o| license_purchases : "menagihkan"
    licenses ||--o{ license_purchases : "kontrak baru"
    suppliers ||--o{ license_purchases : "dibayar ke"
    users ||--o{ notifications : "menerima"

    suppliers {
        TEXT id PK
        TEXT name UK
        TEXT address
        TEXT bank_name
        TEXT account_number
        TEXT account_holder
        TEXT contact_email
        TEXT status
    }
    songs {
        TEXT id PK
        TEXT title
        TEXT artist
        TEXT supplier_id FK
        TEXT album
        TEXT genre
        INT duration_sec
        INT release_year
        TEXT isrc UK
    }
    licenses {
        TEXT id PK
        TEXT supplier_id FK
        TEXT song_id FK "NULL = blanket"
        TEXT start_date
        TEXT end_date
        TEXT territories "ID,MY,SG / WW"
        REAL royalty_rate
        TEXT status
    }
    playback_records {
        INT id PK
        TEXT period "YYYY-MM"
        TEXT song_id FK
        TEXT country
        INT play_count
        TEXT source
        TEXT batch_ref
    }
    royalties {
        TEXT id PK
        INT playback_id FK
        TEXT song_id FK
        TEXT supplier_id FK
        TEXT license_id FK
        INT play_count
        REAL rate
        REAL amount
        TEXT payment_status
        TEXT finance_ref
        TEXT payment_ref
    }
    api_logs {
        INT id PK
        TEXT direction
        TEXT sender
        TEXT receiver
        TEXT endpoint
        TEXT method
        INT status_code
        TEXT message
    }
    users {
        TEXT id PK "USR-001"
        TEXT username UK
        TEXT password_hash
        TEXT full_name
        TEXT role "manager / pegawai"
        TEXT hrm_employee_id UK "EMP-001"
        INT active
    }
    negotiations {
        TEXT id PK "NEG-0001"
        TEXT type "perpanjangan / pembelian baru"
        TEXT license_id FK "wajib untuk perpanjangan"
        TEXT supplier_id FK
        TEXT song_id FK
        TEXT assigned_by FK
        TEXT assigned_to FK
        TEXT due_date
        TEXT status
        TEXT proposed_start_date
        TEXT proposed_end_date
        TEXT proposed_territories
        REAL proposed_rate
        REAL license_fee
        TEXT result_notes
        TEXT result_license_id FK
    }
    license_purchases {
        TEXT id PK "BLI-0001"
        TEXT negotiation_id FK, UK
        TEXT license_id FK
        TEXT supplier_id FK
        REAL amount
        TEXT payment_status
        TEXT finance_ref
        TEXT payment_ref
        INT submit_attempts
    }
    notifications {
        INT id PK
        TEXT user_id FK
        TEXT type
        TEXT ref_id
        TEXT message
        INT is_read
    }
```
Tabel tambahan `activities` menyimpan aktivitas untuk panel "Aktivitas terbaru".
Data cuti dan gaji **tidak** disimpan di SCM (selalu dibaca/dikirim ke HRM dan Keuangan).
Struktur lengkap (tipe, CHECK, UNIQUE, ON DELETE) ada di `database/schema.sql`.

Relasi FK memakai `ON DELETE RESTRICT`: pemasok yang masih punya lagu/kontrak, atau lagu/kontrak yang sudah
dipakai royalti/negosiasi/pembelian lisensi, tidak bisa dihapus (API mengembalikan `409` dengan pesan yang jelas).
`notifications.user_id` memakai `ON DELETE CASCADE`.

---

## 4. Data awal (seed)
Tanggal kontrak dibuat **relatif terhadap tanggal hari ini** agar status demo selalu konsisten.

| Kontrak | Pemasok | Cakupan | Wilayah | Tarif | Status saat demo |
|---|---|---|---|---|---|
| LIC-001 | LBL-001 Nusantara Records | semua lagu | ID, MY, SG | Rp50 | aktif |
| LIC-002 | LBL-002 Arunika Musik Distribusi | semua lagu | ID | Rp45 | aktif |
| LIC-003 | LBL-003 Sora Sound Label | semua lagu | ID | Rp55 | **hampir habis** (15 hari) |
| LIC-004 | LBL-004 Kopi Senja Records | semua lagu | ID, MY, SG, TH, PH | Rp40 | aktif |
| LIC-005 | LBL-005 Lautan Biru Distribution | semua lagu | ID | Rp60 | **kedaluwarsa** |
| LIC-006 | LBL-005 Lautan Biru Distribution | semua lagu | MY, SG | Rp52 | aktif |
| LIC-007 | LBL-002 Arunika Musik Distribusi | TRK-0006 saja | ID, MY, SG | Rp70 | aktif (khusus lagu) |

20 lagu (TRK-0001..0020, 4 per pemasok) dan 4 royalti contoh periode bulan lalu (status belum diajukan, diajukan, dibayar).

| Akun | Username | Peran | ID HRM | Status di mock HRM |
|---|---|---|---|---|
| USR-001 Andi Wijaya | `ADMIN_USERNAME` (default `admin`) | manager | EMP-001 | aktif |
| USR-002 Sinta Maharani | `sinta` | pegawai | EMP-002 | aktif |
| USR-003 Budi Santoso | `budi` | pegawai | EMP-003 | **cuti** |
| (tanpa akun) Dewi Lestari | – | – | EMP-004 | aktif |

Negosiasi contoh: **NEG-0001** perpanjangan LIC-005 berstatus `gagal` (pegawai Sinta). LIC-003 **sengaja tanpa
negosiasi** agar muncul sebagai notifikasi "hampir habis" saat demo. Belum ada pembelian lisensi (BLI-0001 terbentuk
saat demo). Semua nama pemasok, lagu, artis, dan pegawai adalah **fiktif**.
