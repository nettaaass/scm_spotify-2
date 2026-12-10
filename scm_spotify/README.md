# SCM Spotify — Supply Chain Management System

Aplikasi web Supply Chain Management untuk simulasi Spotify (proyek UAS). Mengelola pemasok konten musik,
katalog lagu, kontrak lisensi, ketersediaan lagu per negara, perhitungan royalti, **negosiasi kontrak oleh
pegawai SCM**, pembelian lisensi, serta integrasi REST API dengan sistem **CRM**, **HRM**, dan **Keuangan**
kelompok lain. Login memakai akun **Manager** dan **Pegawai** dengan hak akses berbeda.

| Komponen | Teknologi |
|---|---|
| Frontend | HTML, CSS, JavaScript (tanpa framework) |
| Backend | Python Flask |
| Database | SQLite (dibuat otomatis) |
| API | REST + JSON, autentikasi token |
| Ekspos internet | Ngrok |
| Pengujian | Postman (koleksi siap impor di `postman/`) |

Dokumentasi lain:
- [`docs/API.md`](docs/API.md) — dokumentasi seluruh endpoint + contoh request/response JSON
- [`docs/INTEGRASI_DAN_PENGUJIAN.md`](docs/INTEGRASI_DAN_PENGUJIAN.md) — skenario integrasi CRM/HRM/Keuangan, Ngrok, Postman
- [`docs/ANALISIS_DAN_DATABASE.md`](docs/ANALISIS_DAN_DATABASE.md) — analisis kebutuhan, ERD, aturan bisnis, alur status negosiasi

---

## 1. Fitur

| Menu | Fungsi |
|---|---|
| **Dashboard** | Total pemasok, total lagu, kontrak aktif / hampir habis / kedaluwarsa, **negosiasi aktif**, **pembelian lisensi menunggu**, ringkasan royalti, ketersediaan katalog per negara, aktivitas & log API terbaru, status koneksi CRM/HRM/Keuangan |
| **Lonceng notifikasi** | Di header semua halaman: kontrak hampir habis/kedaluwarsa (Manager, dengan tombol **Buat negosiasi**), tugas negosiasi (Pegawai), hasil negosiasi |
| **Pemasok** | CRUD pemasok (Manager), pencarian & filter status |
| **Katalog Lagu** | CRUD lagu (Manager), pencarian, filter pemasok & negara, filter tersedia/tidak, cek ketersediaan + alasannya |
| **Kontrak Lisensi** | CRUD kontrak (Manager), status otomatis, kolom **negosiasi terakhir**, tombol **Buat negosiasi** |
| **Negosiasi** | Manager: buat negosiasi (pegawai **dipilih HRM** lewat `POST /v1/tugas`: karyawan LIS aktif dengan tugas paling sedikit), setujui/tolak/batalkan, panel permintaan lisensi dari CRM. Pegawai: tugas miliknya, **Mulai**, **Kirim hasil**. Status tugas di HRM ikut diperbarui otomatis (dikerjakan / selesai) dan tampil di detail negosiasi |
| **Royalti** | Terima rekap pemutaran CRM, hitung royalti otomatis, filter, **ajukan ke Keuangan** (Manager), kirim ulang jika gagal, rincian, **Unduh PDF** voucher utang / bukti pembayaran dari Keuangan |
| **Pembelian Lisensi** | Tagihan hasil negosiasi berbiaya, **ajukan / kirim ulang ke Keuangan** (Manager), simulasi bayar (mock), rincian, **Unduh PDF** dari Keuangan |
| **Cuti** | Ajukan cuti ke HRM + riwayat statusnya (semua peran, tidak disimpan di SCM) |
| **Gaji Saya** | Gaji per periode dari Keuangan (semua peran, tidak disimpan di SCM), **Unduh slip gaji PDF** per periode |
| **Log API** | Waktu, arah, pengirim, penerima, endpoint, metode, status, keterangan, durasi; filter & auto-refresh |

Tambahan: login per akun (password ter-hash), hak akses per peran, token API, validasi input, pencegahan duplikat,
mode **mock** CRM/HRM/Keuangan, mode gagal (uji kirim ulang), dan **reset data demo**.

---

## 2. Struktur folder

```
scm_spotify/
├── app.py                      # Entry point Flask (create_app, logging API, error handler)
├── config.py                   # Konfigurasi dari environment variable (.env)
├── requirements.txt
├── .env.example                # Contoh konfigurasi (salin ke .env)
├── database/
│   ├── db.py                   # Koneksi SQLite, auto-create, reset demo
│   ├── schema.sql              # Script pembuatan tabel + relasi FK
│   ├── seed.py                 # Data awal (3 akun, 5 pemasok, 20 lagu, 7 kontrak, 4 royalti, 1 negosiasi)
│   └── scm.db                  # File database (otomatis dibuat saat start pertama)
├── routes/                     # Lapisan API (HTTP)
│   ├── common.py               # Auth token/session, current_user(), require_role(), format respons, validasi
│   ├── dashboard.py            # Halaman web, login (tabel users), data dashboard, log, koneksi
│   ├── suppliers.py            # /api/suppliers (CRUD)
│   ├── songs.py                # /api/songs (CRUD, filter, ketersediaan)
│   ├── licenses.py             # /api/licenses (CRUD, kontrak perlu negosiasi)
│   ├── negotiations.py         # /api/negotiations, /api/employees (HRM), /api/license-demand (CRM)
│   ├── royalties.py            # /api/royalties (ajukan ke Keuangan)
│   ├── license_purchases.py    # /api/license-purchases (ajukan ke Keuangan)
│   ├── hr.py                   # /api/leave (HRM), /api/payroll + slip PDF (Keuangan), /api/notifications
│   ├── integrations.py         # /v1/* endpoint untuk CRM dan Keuangan
│   └── mock.py                 # /mock/* server tiruan CRM/HRM/Keuangan
├── services/                   # Logika bisnis
│   ├── license_service.py      # Status kontrak, notifikasi kontrak, ketersediaan lagu, validasi kontrak
│   ├── negotiation_service.py  # Alur status negosiasi, cek cuti HRM, persetujuan → kontrak baru + tagihan
│   ├── purchase_service.py     # Data & ringkasan tagihan pembelian lisensi
│   ├── royalty_service.py      # Rekap pemutaran & rumus royalti
│   └── integration_service.py  # Panggilan keluar ke Keuangan/HRM/CRM, payload, parser toleran, log, cek koneksi
├── templates/                  # base, login, dashboard, suppliers, catalog, contracts, negotiations,
│                               # royalties, purchases, leave, payroll, logs
├── static/css/style.css
├── static/js/                  # app.js (helper) + 1 file per halaman
├── postman/                    # Koleksi & environment Postman
└── docs/                       # Dokumentasi
```

---

## 3. Instalasi & menjalankan di macOS

### 3.1 Prasyarat
```bash
# Cek Python (butuh 3.9+). macOS biasanya sudah punya python3.
python3 --version
# Jika belum ada, pasang lewat Homebrew:
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
brew install python
```

### 3.2 Pasang & jalankan
```bash
cd scm_spotify

# 1) Virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 2) Dependensi
pip install -r requirements.txt

# 3) Konfigurasi
cp .env.example .env
#    buka .env lalu ganti SECRET_KEY, SCM_API_TOKEN, SCM_CLIENTS, ADMIN_PASSWORD, PEGAWAI_PASSWORD
#    buat token acak:  python3 -c "import secrets;print(secrets.token_urlsafe(24))"

# 4) Jalankan
python app.py
```
Buka **http://127.0.0.1:5000** lalu login dengan salah satu akun di bagian 3.4.

Database `database/scm.db` beserta tabel dan data awal **dibuat otomatis** saat pertama kali dijalankan.
Untuk mengembalikan data ke kondisi awal: login sebagai Manager lalu klik tombol merah **Reset data demo** di
kanan atas (ada konfirmasi), atau jalankan `python -m database.seed`. Reset hanya mengubah data SCM: data di
CRM/HRM/Keuangan tidak ikut berubah, akun login tetap memakai password dari `.env`, token OAuth ke sistem lain
diminta ulang, dan data mock dikosongkan. Skrip demo bersama juga bisa memanggil `POST /v1/demo/reset` dengan
client `demo` (tambahkan `demo:<secret>` ke `SCM_CLIENTS`).

> **Sebelum demo UAS, klik Reset data demo.** Tanggal kontrak seed dibuat relatif terhadap hari reset, sehingga
> LIC-003 selalu "hampir habis" (15 hari lagi) dan LIC-005 "kedaluwarsa" pada hari demo.
>
> Database lama (sebelum revisi) tetap bisa dipakai: saat start, tabel baru dibuat otomatis dan akun demo
> ditambahkan. Namun data negosiasi/notifikasi baru lengkap setelah **Reset data demo**.

### 3.3 ⚠️ Port 5000 di macOS (AirPlay Receiver)
macOS Monterey ke atas memakai port 5000 untuk **AirPlay Receiver**. Gejalanya: `Address already in use`
atau browser menampilkan `403 Forbidden`. Pilih salah satu solusi:
- Matikan: **System Settings → General → AirDrop & Handoff → AirPlay Receiver = Off**, atau
- Ganti port di `.env`: `FLASK_PORT=5050` lalu buka `http://127.0.0.1:5050` (URL mock ikut menyesuaikan otomatis).

### 3.4 Akun, peran & token
Akun disimpan di tabel `users` (password di-hash dengan `werkzeug.security`). Akun bawaan dibuat saat seed dan
username/password dan ID pegawai HRM-nya **disinkronkan dengan `.env` setiap aplikasi start** (juga saat Reset data demo).
ID HRM diatur lewat `DEMO_HRM_IDS` (urutan admin, sinta, budi); default `EMP-012,EMP-011,EMP-010` = pegawai divisi LIS di HRM kelompok besar (mock HRM memakai data yang sama):

| ID | Username | Password (`.env`) | Peran | ID pegawai HRM | Keterangan demo |
|---|---|---|---|---|---|
| USR-001 | `ADMIN_USERNAME` (default `admin`) | `ADMIN_PASSWORD` | Manager | EMP-012 | Jihan Maharani |
| USR-002 | `sinta` | `PEGAWAI_PASSWORD` | Pegawai | EMP-011 | Dimas Pratama, aktif |
| USR-003 | `budi` | `PEGAWAI_PASSWORD` | Pegawai | EMP-010 | Kartika Dewi, **cuti** di mock HRM |

| Aksi | Manager | Pegawai |
|---|---|---|
| Lihat dashboard, pemasok, katalog, kontrak, royalti, pembelian lisensi, log | ya | ya |
| Tambah/ubah/hapus pemasok, lagu, kontrak | ya | tidak (403) |
| Ajukan royalti / pembelian lisensi ke Keuangan, reset demo | ya | tidak (403) |
| Buat, setujui, tolak, batalkan negosiasi; lihat pegawai HRM | ya | tidak (403) |
| Lihat negosiasi | semua | hanya miliknya |
| Mulai dan kirim hasil negosiasi | – | hanya miliknya |
| Ajukan/lihat cuti, lihat gaji sendiri | ya | ya |

| Kegunaan | Variabel `.env` | Dipakai oleh |
|---|---|---|
| Akun demo | `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `PEGAWAI_PASSWORD` | Anggota kelompok SCM (browser) |
| Client SCM per kelompok | `SCM_CLIENTS` (`crm:secret,hrm:secret,keuangan:secret`), `OAUTH_TOKEN_TTL` | Kelompok lain memanggil `/v1/*` dengan `Authorization: Bearer <access_token>` dari `POST /oauth/token`, **atau** langsung `Authorization: Bearer <client_secret>` / `X-API-Key: <client_secret>` (token statis) |
| Token API SCM (lama) | `SCM_API_TOKEN` | Tetap diterima di `/v1/*`; di `/api/*` diperlakukan sebagai **Manager** — jangan dibagikan jika kelompok lain sudah memakai OAuth |
| OAuth ke sistem lain | `KEUANGAN_/HRM_/CRM_` + `CLIENT_ID`, `CLIENT_SECRET`, `TOKEN_PATH` | SCM meminta token ke `{BASE_URL}{TOKEN_PATH}` (default `/oauth/token`) sebelum memanggil API kelompok lain |
| Token statis ke sistem lain | `KEUANGAN_API_TOKEN`, `HRM_API_TOKEN`, `CRM_API_TOKEN` | Dipakai hanya jika `*_CLIENT_SECRET` kosong |

**Alur OAuth (client credentials).**
- *Masuk ke SCM:* sistem lain mengirim `POST /oauth/token` berisi `grant_type=client_credentials`, `client_id`,
  `client_secret` (JSON atau form). SCM membalas `{access_token, token_type:"Bearer", expires_in:3600}`.
  Token berlaku di semua `/v1/*` (bukan `/api/*`), dan otomatis batal jika secret client diganti di `SCM_CLIENTS`.
  Kelompok yang kodenya hanya mengenal token tetap (CRM & Keuangan) boleh mengirim `client_secret` langsung sebagai
  Bearer / `X-API-Key`; hak aksesnya sama (hanya `/v1/*`).
- *Keluar dari SCM:* jika `*_CLIENT_SECRET` diisi, SCM meminta token (JSON; diulang sebagai form jika ditolak
  `400`/`415`), menyimpannya sampai `expires_in` habis (50 menit jika tidak ada), dan saat mendapat `401` meminta
  token baru satu kali lalu mengulang request. Semua permintaan token tercatat di **Log API** (tanpa secret).

Jika variabel belum diisi, aplikasi membuat nilai acak sementara dan menampilkannya di terminal saat start.
Token **tidak pernah** ditulis di source code. Jangan commit file `.env` (sudah ada di `.gitignore`).

---

## 4. Ngrok (agar API bisa diakses kelompok lain)

### 4.1 Instalasi di macOS
```bash
brew install ngrok
# Daftar gratis di https://dashboard.ngrok.com lalu salin authtoken dari menu "Your Authtoken"
ngrok config add-authtoken <AUTHTOKEN_ANDA>
```
Authtoken disimpan oleh ngrok di file konfigurasinya sendiri — tidak perlu (dan jangan) dimasukkan ke source code.

### 4.2 Menjalankan Flask + Ngrok
Terminal 1:
```bash
source .venv/bin/activate
python app.py                 # server lokal di port 5000
```
Terminal 2:
```bash
ngrok http 5000               # sesuaikan jika FLASK_PORT diganti
```
Ngrok menampilkan URL publik, contoh `https://a1b2-36-71-10-20.ngrok-free.app`. Uji:
```bash
curl https://a1b2-36-71-10-20.ngrok-free.app/v1/health
# minta token OAuth sebagai client "crm", lalu panggil API
curl -X POST https://a1b2-36-71-10-20.ngrok-free.app/oauth/token -H "Content-Type: application/json"      -d '{"grant_type":"client_credentials","client_id":"crm","client_secret":"<secret crm>"}'
curl -H "Authorization: Bearer <access_token>" "https://a1b2-36-71-10-20.ngrok-free.app/v1/konten?negara=ID"
```
Bagikan ke tiap kelompok: **URL Ngrok** + **pasangan `client_id`/`client_secret` miliknya** (dari `SCM_CLIENTS`;
secret ini bisa dipakai lewat OAuth atau langsung sebagai token statis)
+ `docs/API.md`. Masukkan juga secret yang mereka berikan untuk SCM ke `*_CLIENT_SECRET` di `.env`.

### 4.3 Jika URL Ngrok berubah
URL ngrok gratis berubah setiap kali ngrok di-restart.
1. **URL SCM berubah** → isi `PUBLIC_BASE_URL=<url baru>` di `.env`, restart Flask, lalu kabari kelompok lain URL barunya.
   (`PUBLIC_BASE_URL` dipakai sebagai `callback_status_url` yang dikirim ke Keuangan.)
2. **URL kelompok lain berubah** → ganti `KEUANGAN_BASE_URL` / `HRM_BASE_URL` / `CRM_BASE_URL` di `.env`, restart Flask.
   Tidak ada URL yang di-hardcode di kode.
3. Tips: akun ngrok gratis mendapat satu **static domain** (menu *Domains*). Jalankan
   `ngrok http --url=<domain-anda>.ngrok-free.app 5000` agar URL tidak berubah-ubah.

### 4.4 Keamanan saat diekspos
- Semua endpoint `/v1/*` (kecuali `/v1/health`) wajib token; dashboard & `/api/*` wajib login atau token,
  dan aksi tertentu dibatasi per peran (lihat 3.4).
- File `scm.db` tidak berada di folder `static/`, sehingga **tidak dapat diunduh** lewat URL.
- Untuk integrasi nyata set `MOCK_MODE=false` agar endpoint `/mock/*` tidak aktif.
- Ngrok gratis menampilkan halaman peringatan untuk browser; klien API cukup menambahkan header
  `ngrok-skip-browser-warning: true` (SCM sudah otomatis mengirim header ini ke kelompok lain).

---

## 5. Mode mock vs integrasi nyata

| | `MOCK_MODE=true` (default) | Integrasi nyata |
|---|---|---|
| Keuangan | `http://127.0.0.1:5000/mock/keuangan` (tagihan royalti & lisensi, gaji) | `KEUANGAN_BASE_URL=https://<ngrok-keuangan>` |
| HRM | `http://127.0.0.1:5000/mock/hrm` (daftar pegawai, cuti) | `HRM_BASE_URL=https://<ngrok-hrm>` |
| CRM | `/mock/crm` (tombol *Terima rekap CRM*, permintaan lisensi) | CRM memanggil `POST /v1/pemutaran/rekap` sendiri |
| Indikator koneksi | kuning "terhubung (mock)" | hijau "terhubung" / merah "tidak terhubung" |

Mock hanya untuk uji internal — status "terhubung (mock)" **bukan** bukti integrasi dengan kelompok lain berhasil.
Integrasi dianggap berhasil jika log API menampilkan request dari/ke server kelompok lain dengan status 2xx.
Jika `MOCK_MODE=true` tetapi `KEUANGAN_BASE_URL` diisi, SCM memakai URL yang diisi (bisa dicampur per sistem).

---

## 6. Alur demo (±10 menit, `MOCK_MODE=true`, setelah **Reset data demo**)
1. **Login Manager** → lonceng menampilkan **LIC-003 hampir habis** dan **LIC-005 kedaluwarsa**. Tunjukkan kartu
   *Negosiasi aktif* dan *Pembelian lisensi menunggu* di Dashboard.
2. Di notifikasi LIC-003 klik **Buat negosiasi** → dropdown pegawai menampilkan *EMP-010 Kartika · cuti* (tidak bisa
   dipilih). Pilih **EMP-011 Dimas**, tenggat 7 hari → **Tugaskan**. (Opsional: Postman memaksa EMP-010 → `409`.)
3. **Keluar** → login **sinta** → lonceng *Tugas negosiasi* → menu **Tugas negosiasi** → **Mulai** → **Kirim hasil**:
   sepakat, wilayah ID,MY, tarif 58, biaya lisensi **15.000.000**.
4. **Keluar** → login Manager → **Negosiasi** → **Setujui** → kontrak baru (mis. LIC-008) mulai sehari setelah LIC-003
   berakhir; LIC-003 hilang dari lonceng; **Pembelian lisensi** menampilkan **BLI-0001** *Belum diajukan*.
5. **Pembelian lisensi** → **Ajukan** → *Diajukan* → **Simulasi bayar** → *Dibayar*. Uji kirim ulang: Postman
   `Mock Keuangan mode gagal ON` → ajukan tagihan lain → *Gagal kirim* → mode gagal OFF → **Kirim ulang**.
6. Login **sinta** → **Cuti** → ajukan cuti → riwayat berstatus *Diajukan*; **Gaji saya** menampilkan 3 periode.
   Di Postman, coba tambah pemasok / ajukan royalti dengan sesi Pegawai → `403`.
7. Alur lama tetap: **Katalog** (ID vs MY untuk TRK-0017), **Royalti** → terima rekap CRM → ajukan → simulasi bayar.
8. **Log API** → tunjukkan panggilan baru: `GET /v1/karyawan`, `POST /v1/cuti`, `GET /v1/gaji`,
   `POST /v1/pembelian-lisensi`, `PUT /v1/pembelian-lisensi/.../status`, `GET /v1/permintaan-lisensi`.

---

## 7. Troubleshooting
| Masalah | Solusi |
|---|---|
| `ModuleNotFoundError: flask` | Aktifkan venv: `source .venv/bin/activate`, lalu `pip install -r requirements.txt` |
| `Address already in use` / 403 di port 5000 | Lihat bagian 3.3 (AirPlay Receiver) |
| API SCM mengembalikan 401 | Kirim `Authorization: Bearer <client_secret>` / `X-API-Key: <client_secret>`, atau minta token di `POST /oauth/token` (berlaku 1 jam) lalu kirim `Authorization: Bearer <access_token>` |
| `POST /oauth/token` membalas `invalid_client` | `client_id`/`client_secret` tidak cocok dengan `SCM_CLIENTS` di `.env` SCM (ingat restart setelah mengubah `.env`) |
| Log API: "Permintaan token OAuth ditolak …" | `*_CLIENT_ID`/`*_CLIENT_SECRET`/`*_TOKEN_PATH` untuk sistem tersebut salah; cocokkan dengan yang diberikan kelompoknya |
| API mengembalikan 403 | Akun Pegawai mencoba aksi khusus Manager (lihat tabel hak akses 3.4) |
| Tidak bisa login setelah ganti `.env` | Restart aplikasi; password akun bawaan disinkronkan dari `.env` saat start |
| Buat negosiasi gagal `502` | HRM tidak dapat dihubungi sehingga status cuti tidak bisa dicek; periksa `HRM_BASE_URL` / mode gagal mock |
| Indikator Keuangan/HRM merah | Server kelompok lain belum jalan / URL Ngrok berubah → perbarui `.env`, restart |
| Data kacau setelah demo | Klik **Reset data demo** atau `python -m database.seed` |
| Ingin mulai dari database kosong | Hentikan server, hapus `database/scm.db*`, jalankan ulang `python app.py` |
