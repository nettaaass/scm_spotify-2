# Dokumentasi API — SCM Spotify v1

**Base URL**
- Lokal: `http://127.0.0.1:5000`
- Publik: `https://<subdomain>.ngrok-free.app` (lihat README bagian Ngrok)

**Autentikasi** — semua endpoint `/v1/*` kecuali `/v1/health` wajib token. Ada tiga cara:

1. **OAuth2 client credentials (disarankan, sesuai dokumen kelompok besar).** Minta token dulu:
   ```
   POST /oauth/token
   Content-Type: application/json          # atau application/x-www-form-urlencoded

   { "grant_type": "client_credentials", "client_id": "crm", "client_secret": "<secret dari SCM>" }
   ```
   Response `200`:
   ```json
   { "access_token": "eyJjaWQiOiJjcm0i…", "token_type": "Bearer", "expires_in": 3600 }
   ```
   Lalu kirim di setiap request `/v1/*`:
   ```
   Authorization: Bearer <access_token>
   ```
   Pasangan `client_id`/`client_secret` diatur di `.env` SCM (`SCM_CLIENTS=crm:…,hrm:…,keuangan:…`);
   tiap kelompok hanya menerima pasangan miliknya. HTTP Basic (`client_id:client_secret`) juga diterima.
   Simpan token sampai `expires_in` habis; jika mendapat `401`, minta token baru.

   | Kondisi | Respons |
   |---|---|
   | `client_id` / `client_secret` kosong | `400` `{"error":"invalid_request", …}` |
   | `grant_type` selain `client_credentials` | `400` `{"error":"unsupported_grant_type", …}` |
   | Pasangan salah | `401` `{"error":"invalid_client", …}` |

   Token OAuth (dan secret pada cara 2) hanya berlaku untuk `/v1/*` (tidak memberi akses `/api/*` dashboard dan tidak bisa
   memanggil `/v1/demo/reset`). Token otomatis batal jika secret client diganti/dihapus di `SCM_CLIENTS`.

2. **Secret kelompok sebagai token statis.** Bagi sistem yang memanggil SCM dengan token tetap (tanpa OAuth),
   `client_secret` dari SCM boleh dikirim langsung:
   ```
   Authorization: Bearer <client_secret>
   ```
   atau
   ```
   X-API-Key: <client_secret>
   ```
   Hak aksesnya sama dengan token OAuth (hanya `/v1/*`), dan nama kelompok tetap tercatat di Log API.

3. **Token statis lama** (nilai `SCM_API_TOKEN` di `.env` SCM) — tetap diterima, tetapi juga membuka `/api/*`
   sebagai Manager, jadi sebaiknya tidak dibagikan ke kelompok lain:
   ```
   Authorization: Bearer <SCM_API_TOKEN>
   ```
   atau
   ```
   X-API-Key: <SCM_API_TOKEN>
   ```

**Header yang disarankan**
```
Content-Type: application/json
X-Client-System: CRM            # atau Keuangan — supaya tercatat rapi di Log API SCM
ngrok-skip-browser-warning: true
```

**Format respons standar**
```json
// sukses
{ "status": "sukses", "pesan": "…", "data": { … } }
// error
{ "status": "error", "kode": 422, "pesan": "…", "error": "…", "detail": { … } }
```
Key `error` (isi sama dengan `pesan`) disediakan untuk format kontrak bersama `{"error": "pesan"}`.
Nilai uang (`total_royalti`, `nominal`, `tarif_*`) dikirim sebagai **integer** (`500000`, bukan `500000.0`);
hanya tarif pecahan seperti `12.5` yang tetap desimal.

| Kode | Arti |
|---|---|
| 200 / 201 | Berhasil / data dibuat |
| 400 / 422 | Body tidak valid / validasi gagal |
| 401 | Token tidak ada / salah / kedaluwarsa, atau belum login |
| 403 | Peran pengguna tidak diizinkan (mis. Pegawai mencoba menambah pemasok) |
| 404 | Data tidak ditemukan |
| 409 | Konflik: duplikat, status tidak mengizinkan, pegawai sedang cuti |
| 502 | Sistem tujuan (Keuangan/HRM) gagal dihubungi — bisa dikirim ulang |

---

## Ringkasan endpoint

| Arah | Metode | Endpoint | Fungsi |
|---|---|---|---|
| – | GET | `/v1/health` | Cek server SCM (tanpa token) |
| Semua → SCM | POST | `/oauth/token` | Minta access token OAuth (client credentials) |
| CRM → SCM | GET | `/v1/konten?negara=ID` | Katalog lagu + status ketersediaan |
| CRM → SCM | GET | `/v1/konten/{id}/ketersediaan?negara=ID` | Cek satu lagu boleh diputar atau tidak |
| CRM → SCM | POST | `/v1/pemutaran/rekap` | Kirim rekap jumlah pemutaran |
| CRM → SCM | POST | `/v1/pemutaran` | Alias dari `/v1/pemutaran/rekap` (handler sama) |
| Keuangan → SCM | GET | `/v1/pemasok/{id}` | Data pemasok + rekening |
| Keuangan → SCM | GET | `/v1/royalti/{id}` | Detail tagihan royalti |
| Keuangan → SCM | PUT | `/v1/royalti/{id}/status` | Update status pembayaran |
| SCM → Keuangan | POST | `/v1/royalti/{id}/ajukan` | Memicu SCM mengirim tagihan ke Keuangan |
| Keuangan → SCM | GET | `/v1/pembelian-lisensi/{id}` | Detail tagihan pembelian lisensi |
| Keuangan → SCM | PUT | `/v1/pembelian-lisensi/{id}/status` | Update status pembayaran pembelian lisensi |
| SCM → Keuangan | POST | `/v1/pembelian-lisensi/{id}/ajukan` | Memicu SCM mengirim tagihan pembelian lisensi |
| – | POST | `/v1/demo/reset` | Reset data demo SCM: login Manager, `SCM_API_TOKEN`, atau client `demo` (skrip demo bersama). Client crm/hrm/keuangan → `403` |

Endpoint yang **dipanggil SCM** di server kelompok lain (dapat diatur di `.env`):

| Tujuan | Metode | URL | Variabel `.env` |
|---|---|---|---|
| Keuangan | POST | `{KEUANGAN_BASE_URL}{KEUANGAN_ROYALTY_PATH}` (default `/v1/royalti`) | `KEUANGAN_BASE_URL` |
| Keuangan | POST | `{KEUANGAN_BASE_URL}{KEUANGAN_LICENSE_PATH}` (default `/v1/pembelian-lisensi`) | `KEUANGAN_LICENSE_PATH` |
| Keuangan | GET | `{KEUANGAN_BASE_URL}{KEUANGAN_PAYROLL_PATH}?id_pegawai=EMP-011` (default `/v1/gaji`) | `KEUANGAN_PAYROLL_PATH` |
| HRM | GET | `{HRM_BASE_URL}{HRM_EMPLOYEE_PATH}?divisi=LIS` (default `/v1/karyawan`) | `HRM_BASE_URL`, `HRM_EMPLOYEE_PATH`, `HRM_DIVISION` |
| HRM | POST | `{HRM_BASE_URL}{HRM_LEAVE_PATH}` (default `/v1/cuti`) | `HRM_LEAVE_PATH` |
| HRM | POST | `{HRM_BASE_URL}{HRM_TASK_PATH}` (default `/v1/tugas`) saat negosiasi dibuat | `HRM_TASK_PATH` (kosong = nonaktif) |
| HRM | GET | `{HRM_BASE_URL}{HRM_TASK_PATH}/{tugas_id}` (status tugas, di detail negosiasi) | `HRM_TASK_PATH` |
| HRM | PUT | `{HRM_BASE_URL}{HRM_TASK_STATUS_PATH}` (usulan, mis. `/v1/tugas/{id}/status`) | `HRM_TASK_STATUS_PATH` (kosong = tidak dikirim) |
| HRM | GET | `{HRM_BASE_URL}{HRM_LEAVE_PATH}?id_pegawai=EMP-011` | `HRM_LEAVE_PATH` |
| CRM | GET | `{CRM_BASE_URL}{CRM_DEMAND_PATH}` (default `/v1/permintaan-lisensi`, opsional; kosongkan untuk menonaktifkan) | `CRM_BASE_URL`, `CRM_DEMAND_PATH` |
| Semua | POST | `{BASE_URL}{*_TOKEN_PATH}` (default `/oauth/token`) | `*_CLIENT_ID`, `*_CLIENT_SECRET`, `*_TOKEN_PATH` |
| Semua | GET | `{BASE_URL}{*_HEALTH_PATH}` (default `/v1/health`) | `*_HEALTH_PATH` (indikator koneksi: hijau hanya jika dijawab 2xx; 404/401 atau tunnel ngrok offline = merah) |

**Autentikasi panggilan keluar** (per sistem, `*` = `KEUANGAN` / `HRM` / `CRM`):

- **`*_CLIENT_SECRET` diisi → OAuth.** Sebelum memanggil API, SCM meminta token:
  `POST {*_BASE_URL}{*_TOKEN_PATH}` dengan body JSON
  `{"grant_type":"client_credentials","client_id":"<*_CLIENT_ID>","client_secret":"<*_CLIENT_SECRET>"}`.
  Jika ditolak `400`/`415`, permintaan diulang sebagai `application/x-www-form-urlencoded`.
  `access_token` disimpan di memori sampai `expires_in` habis (50 menit jika tidak ada), lalu dikirim sebagai
  `Authorization: Bearer <access_token>`. Jika API membalas `401`, SCM meminta token baru **satu kali** dan
  mengulang request. `*_CLIENT_ID` default `scm`.
- **`*_CLIENT_SECRET` kosong → token statis.** SCM mengirim `*_API_TOKEN` sebagai
  `Authorization: Bearer <token>` dan `X-API-Key: <token>` (perilaku lama).

Semua panggilan keluar juga membawa `ngrok-skip-browser-warning: true`. Setiap panggilan **dan setiap
permintaan token** tercatat di Log API (`api_logs`); `client_secret` tidak pernah dicatat.

---

## 1. Health check
`GET /v1/health`
```json
{
  "status": "sukses",
  "pesan": "SCM server aktif",
  "data": { "sistem": "SCM Spotify", "versi": "1.0", "database": "ok", "waktu_server": "2026-11-25T10:00:00" }
}
```

---

## 2. CRM → SCM

### 2.1 Katalog lagu per negara
`GET /v1/konten?negara=ID`

Query opsional: `q` (cari judul/artis), `id_pemasok`, `hanya_tersedia=true`.

```json
{
  "status": "sukses",
  "pesan": "Katalog lagu untuk negara ID",
  "data": [
    {
      "id_lagu": "TRK-0001", "judul": "Langit Jingga", "artis": "Raka Pratama",
      "album": "Senja di Kota", "genre": "Pop", "durasi_detik": 214, "tahun_rilis": 2024,
      "isrc": "IDNR02400001", "id_pemasok": "LBL-001", "nama_pemasok": "Nusantara Records",
      "tersedia": true, "keterangan": "Kontrak lisensi berlaku untuk wilayah ini"
    },
    {
      "id_lagu": "TRK-0017", "judul": "Biru Samudra", "artis": "Dewa Laut", "…": "…",
      "tersedia": false, "keterangan": "Kontrak untuk wilayah ID sudah kedaluwarsa atau belum berlaku"
    }
  ],
  "negara": "ID",
  "total": 20
}
```

### 2.2 Cek ketersediaan lagu
`GET /v1/konten/TRK-0017/ketersediaan?negara=MY`
```json
{
  "status": "sukses",
  "pesan": "Lagu tersedia untuk diputar",
  "data": {
    "id_lagu": "TRK-0017", "judul": "Biru Samudra", "artis": "Dewa Laut",
    "id_pemasok": "LBL-005", "nama_pemasok": "Lautan Biru Distribution",
    "negara": "MY", "tanggal_cek": "2026-11-25",
    "tersedia": true,
    "alasan": "Kontrak lisensi berlaku untuk wilayah ini",
    "kontrak": { "id_kontrak": "LIC-006", "tanggal_mulai": "2026-09-26", "tanggal_berakhir": "2027-04-24",
                 "wilayah": ["MY", "SG"], "status": "aktif" }
  }
}
```
Jika tidak tersedia: `"tersedia": false`, `"kontrak": null`, dan `alasan` berisi salah satu dari:
pemasok nonaktif · belum ada kontrak · wilayah tidak mencakup negara · kontrak kedaluwarsa/belum berlaku.
Lagu tidak ditemukan → `404`.

### 2.3 Kirim rekap pemutaran
`POST /v1/pemutaran/rekap` (alias: `POST /v1/pemutaran`, perilaku dan respons sama persis)

Request:
```json
{
  "id_rekap": "CRM-REKAP-2026-11-01",
  "periode": "2026-11",
  "items": [
    { "id_lagu": "TRK-0002", "negara": "ID", "jumlah_pemutaran": 10000 },
    { "id_lagu": "TRK-0014", "negara": "MY", "jumlah_pemutaran": 2500 }
  ]
}
```
| Field | Tipe | Keterangan |
|---|---|---|
| `periode` | string `YYYY-MM` | wajib |
| `items[]` | array (1–1000) | wajib. Boleh juga kirim satu item langsung tanpa `items` |
| `items[].id_lagu` | string | wajib, harus ada di katalog SCM |
| `items[].negara` | string ISO-2 | wajib |
| `items[].jumlah_pemutaran` | integer > 0 | wajib |
| `id_rekap` | string | opsional, referensi dari CRM |

Response `201`:
```json
{
  "status": "sukses",
  "pesan": "Rekap pemutaran diterima dan royalti dihitung",
  "data": {
    "periode": "2026-11",
    "diterima": [
      { "id_royalti": "ROY-0005", "id_lagu": "TRK-0002", "negara": "ID", "periode": "2026-11",
        "jumlah_pemutaran": 10000, "id_kontrak": "LIC-001", "tarif_per_pemutaran": 50.0, "total_royalti": 500000.0 },
      { "id_royalti": "ROY-0006", "id_lagu": "TRK-0014", "negara": "MY", "periode": "2026-11",
        "jumlah_pemutaran": 2500, "id_kontrak": "LIC-004", "tarif_per_pemutaran": 40.0, "total_royalti": 100000.0 }
    ],
    "ditolak": [],
    "jumlah_diterima": 2, "jumlah_ditolak": 0, "total_royalti": 600000.0
  }
}
```
Item yang gagal masuk ke `ditolak` (item lain tetap diproses):
```json
"ditolak": [
  { "index": 1, "id_lagu": "TRK-0002", "negara": "ID", "kode": "DUPLIKAT",
    "alasan": "Rekap periode 2026-11 untuk TRK-0002 di ID sudah pernah diterima (ROY-0005)" }
]
```
Kode alasan: `VALIDASI`, `TIDAK_DITEMUKAN`, `DUPLIKAT`, `TIDAK_ADA_LISENSI`.
Semua item duplikat → `409`; semua item ditolak karena sebab lain → `422`.

Aturan perhitungan: `total_royalti = jumlah_pemutaran × tarif_per_pemutaran`, tarif dari kontrak pemasok lagu yang
wilayahnya mencakup negara tersebut dan masa berlakunya beririsan dengan periode. Kontrak khusus lagu
diprioritaskan daripada kontrak blanket (contoh: TRK-0006 memakai LIC-007 Rp70, bukan LIC-002 Rp45).

---

## 3. Keuangan ↔ SCM

### 3.1 Data pemasok
`GET /v1/pemasok/LBL-001`
```json
{
  "status": "sukses", "pesan": "Berhasil",
  "data": {
    "id_pemasok": "LBL-001", "nama": "Nusantara Records",
    "alamat": "Jl. Kemang Raya No. 12, Jakarta Selatan",
    "email": "finance@nusantararecords.example", "status": "aktif",
    "rekening": { "bank": "BCA", "nomor_rekening": "1234567890", "atas_nama": "PT Nusantara Records" }
  }
}
```

### 3.2 Payload tagihan royalti yang DIKIRIM SCM ke Keuangan
SCM memanggil `POST {KEUANGAN_BASE_URL}/v1/royalti` dengan header `Authorization: Bearer <token>` (token OAuth Keuangan, atau `KEUANGAN_API_TOKEN` jika `KEUANGAN_CLIENT_SECRET` kosong):
```json
{
  "sumber": "SCM",
  "id_royalti": "ROY-0001",
  "periode": "2026-10",
  "pemasok": {
    "id_pemasok": "LBL-001", "nama": "Nusantara Records",
    "alamat": "Jl. Kemang Raya No. 12, Jakarta Selatan", "email": "finance@nusantararecords.example",
    "rekening": { "bank": "BCA", "nomor_rekening": "1234567890", "atas_nama": "PT Nusantara Records" }
  },
  "rincian": {
    "id_lagu": "TRK-0001", "judul_lagu": "Langit Jingga", "artis": "Raka Pratama", "negara": "ID",
    "id_kontrak": "LIC-001", "jumlah_pemutaran": 10000, "tarif_per_pemutaran": 50.0,
    "rumus": "10000 x 50 = 500000"
  },
  "total_royalti": 500000.0,
  "mata_uang": "IDR",
  "tanggal_pengajuan": "2026-11-25T10:15:00",
  "callback_status_url": "https://<ngrok-scm>/v1/royalti/ROY-0001/status"
}
```
Respons yang diharapkan dari Keuangan (status 2xx). SCM membaca nomor tagihan dari salah satu field
`id_tagihan` / `id_transaksi` / `id` / `referensi` (boleh di dalam `data`):
```json
{ "status": "sukses", "data": { "id_tagihan": "FIN-0001", "status": "diterima" } }
```
Status royalti di SCM menjadi `diajukan`. Jika Keuangan tidak dapat dihubungi / non-2xx → `gagal kirim`
(bisa dikirim ulang dari dashboard).

Jika Keuangan menjawab **`409`** (tagihan dengan `id_royalti`/`id_pembelian` yang sama sudah tercatat, mis.
kiriman sebelumnya sampai tetapi jawabannya hilang), SCM menganggapnya **terkirim**: status menjadi `diajukan`
dan nomor tagihan dibaca dari `id_tagihan`/`utang_id` di jawaban. Tagihan tidak lagi macet di `gagal kirim`.

### 3.3 Memicu pengajuan dari luar (opsional)
`POST /v1/royalti/ROY-0001/ajukan` → SCM menjalankan langkah 3.2.
```json
{ "status": "sukses", "pesan": "Royalti ROY-0001 berhasil diajukan ke Keuangan",
  "data": { "id_royalti": "ROY-0001", "status_pembayaran": "diajukan", "referensi_keuangan": "FIN-0001" } }
```

### 3.4 Detail royalti
`GET /v1/royalti/ROY-0001`
```json
{
  "status": "sukses", "pesan": "Berhasil",
  "data": {
    "id_royalti": "ROY-0001", "periode": "2026-10", "id_pemasok": "LBL-001", "nama_pemasok": "Nusantara Records",
    "id_lagu": "TRK-0001", "judul_lagu": "Langit Jingga", "negara": "ID", "id_kontrak": "LIC-001",
    "jumlah_pemutaran": 10000, "tarif_per_pemutaran": 50.0, "total_royalti": 500000.0, "mata_uang": "IDR",
    "status_pembayaran": "diajukan", "referensi_keuangan": "FIN-0001",
    "referensi_pembayaran": null, "tanggal_bayar": null
  }
}
```

### 3.5 Update status pembayaran (dipanggil Keuangan)
`PUT /v1/royalti/ROY-0001/status`
```json
{
  "status": "dibayar",
  "referensi_pembayaran": "PAY-2026-0001",
  "tanggal_bayar": "2026-11-30",
  "catatan": "Transfer berhasil"
}
```
`status` yang diterima: `diproses`, `dibayar`, `ditolak` (sinonim: `lunas`/`paid`, `pending`/`processing`, `rejected`/`gagal`).
Response:
```json
{ "status": "sukses", "pesan": "Status pembayaran royalti diperbarui",
  "data": { "id_royalti": "ROY-0001", "status_pembayaran": "dibayar",
            "referensi_pembayaran": "PAY-2026-0001", "tanggal_bayar": "2026-11-30" } }
```
Error: status tidak dikenal `422`; royalti belum diajukan `409`; royalti sudah dibayar lalu diubah `409`; tidak ditemukan `404`.

Siklus status royalti: `belum diajukan → diajukan → diproses → dibayar` (cabang: `gagal kirim` → kirim ulang; `ditolak` → bisa diajukan ulang).

---

## 4. Keuangan ↔ SCM — pembelian lisensi

Tagihan pembelian lisensi dibuat otomatis saat Manager **menyetujui** negosiasi dengan `license_fee > 0`
(lihat bagian 5.2). Alur status dan aturannya **sama persis** dengan royalti.

### 4.1 Payload tagihan yang DIKIRIM SCM ke Keuangan
SCM memanggil `POST {KEUANGAN_BASE_URL}{KEUANGAN_LICENSE_PATH}` (default `/v1/pembelian-lisensi`) dengan
`Authorization: Bearer <token>` (OAuth atau `KEUANGAN_API_TOKEN`, sama seperti 3.2):
```json
{
  "sumber": "SCM",
  "jenis": "pembelian_lisensi",
  "id_pembelian": "BLI-0001",
  "id_negosiasi": "NEG-0002",
  "pemasok": {
    "id_pemasok": "LBL-003", "nama": "Sora Sound Label", "alamat": "Jl. Malioboro No. 7, Yogyakarta",
    "email": "admin@sorasound.example",
    "rekening": { "bank": "BNI", "nomor_rekening": "0987654321", "atas_nama": "CV Sora Sound" }
  },
  "kontrak": { "id_kontrak": "LIC-008", "tanggal_mulai": "2026-12-24", "tanggal_berakhir": "2027-12-24",
               "wilayah": ["ID", "MY"], "tarif_royalti": 58.0 },
  "nominal": 15000000.0,
  "mata_uang": "IDR",
  "tanggal_pengajuan": "2026-12-08T10:00:00",
  "callback_status_url": "https://<ngrok-scm>/v1/pembelian-lisensi/BLI-0001/status"
}
```
Nomor tagihan dibaca dari `id_tagihan` / `id_transaksi` / `id` / `referensi` (boleh di dalam `data`):
```json
{ "status": "sukses", "data": { "id_tagihan": "FIN-LIC-0001", "status": "diterima", "id_pembelian": "BLI-0001" } }
```
Status menjadi `diajukan`; gagal terhubung / non-2xx → `gagal kirim` (bisa dikirim ulang).

### 4.2 Detail pembelian lisensi
`GET /v1/pembelian-lisensi/BLI-0001`
```json
{
  "status": "sukses", "pesan": "Berhasil",
  "data": {
    "id_pembelian": "BLI-0001", "id_negosiasi": "NEG-0002", "jenis_negosiasi": "perpanjangan",
    "id_pemasok": "LBL-003", "nama_pemasok": "Sora Sound Label",
    "id_kontrak": "LIC-008", "id_kontrak_lama": "LIC-003",
    "tanggal_mulai": "2026-12-24", "tanggal_berakhir": "2027-12-24", "wilayah": ["ID", "MY"], "tarif_royalti": 58.0,
    "nominal": 15000000.0, "mata_uang": "IDR",
    "status_pembayaran": "diajukan", "referensi_keuangan": "FIN-LIC-0001",
    "referensi_pembayaran": null, "tanggal_bayar": null
  }
}
```

### 4.3 Update status pembayaran (dipanggil Keuangan)
`PUT /v1/pembelian-lisensi/BLI-0001/status` — body, sinonim status, dan kode error **sama dengan** 3.5:
```json
{ "status": "dibayar", "referensi_pembayaran": "PAY-2026-0101", "tanggal_bayar": "2026-12-10", "catatan": "Transfer berhasil" }
```
```json
{ "status": "sukses", "pesan": "Status pembayaran pembelian lisensi diperbarui",
  "data": { "id_pembelian": "BLI-0001", "status_pembayaran": "dibayar",
            "referensi_pembayaran": "PAY-2026-0101", "tanggal_bayar": "2026-12-10" } }
```

### 4.4 Memicu pengajuan dari luar
`POST /v1/pembelian-lisensi/BLI-0001/ajukan` → SCM menjalankan langkah 4.1.
```json
{ "status": "sukses", "pesan": "Pembelian lisensi BLI-0001 berhasil diajukan ke Keuangan",
  "data": { "id_pembelian": "BLI-0001", "status_pembayaran": "diajukan", "referensi_keuangan": "FIN-LIC-0001" } }
```

---

## 5. Endpoint internal dashboard (`/api/*`)
Dipakai frontend (session login) dan dapat diuji dengan token yang sama. **Akses dengan `SCM_API_TOKEN`
diperlakukan sebagai Manager.** Aksi yang tidak diizinkan untuk peran pengguna → `403`.

### 5.1 Hak akses
| Aksi | Manager | Pegawai |
|---|---|---|
| Lihat dashboard, pemasok, katalog, kontrak, royalti, pembelian lisensi, log | ya | ya |
| Tambah/ubah/hapus pemasok, lagu, kontrak | ya | tidak (403) |
| Ajukan royalti / pembelian lisensi ke Keuangan, reset demo, hapus log | ya | tidak (403) |
| Buat, setujui, tolak, batalkan negosiasi; lihat pegawai HRM & permintaan CRM | ya | tidak (403) |
| Lihat negosiasi | semua | hanya yang `assigned_to` dirinya |
| Mulai dan kirim hasil negosiasi | – (403) | hanya miliknya |
| Ajukan/lihat cuti, lihat gaji sendiri, notifikasi sendiri | ya | ya |

### 5.2 Negosiasi kontrak
Siklus: `ditugaskan → berlangsung → menunggu persetujuan → berhasil`; cabang: hasil `gagal`,
`tolak` (kembali `berlangsung`), `dibatalkan` (dari ditugaskan/berlangsung). Aksi di luar urutan → `409`.

| Metode | Endpoint | Akses | Keterangan |
|---|---|---|---|
| GET | `/api/negotiations` | semua | Filter `status`, `type`, `assigned_to` (USR-/EMP-). Pegawai hanya miliknya |
| POST | `/api/negotiations` | manager | Buat & tugaskan (pegawai dipilih HRM jika `HRM_TASK_PATH` diisi) |
| GET | `/api/negotiations/{id}` | sesuai akses | Detail + `kontrak_lama`, `kontrak_hasil`, `pembelian_lisensi` |
| POST | `/api/negotiations/{id}/start` | pegawai pemilik | `ditugaskan → berlangsung` |
| POST | `/api/negotiations/{id}/result` | pegawai pemilik | Kirim hasil `sepakat` / `gagal` |
| POST | `/api/negotiations/{id}/approve` | manager | Buat kontrak baru (+ tagihan jika ada biaya) |
| GET | `/api/negotiations/{id}/hrm-task` | sesuai akses | Status tugas di HRM (live). Manager: catat ulang ke HRM jika belum tercatat |
| POST | `/api/negotiations/{id}/hrm-sync` | manager | Kirim ulang tugas & status terbaru ke HRM (jika sinkron sebelumnya gagal) |
| POST | `/api/negotiations/{id}/reject` | manager | Body `{"alasan": "..."}` → kembali `berlangsung` |
| POST | `/api/negotiations/{id}/cancel` | manager | Body opsional `{"alasan": "..."}` → `dibatalkan` |

**Buat negosiasi** — `POST /api/negotiations`
```json
{ "type": "perpanjangan", "license_id": "LIC-003", "assigned_to": "USR-002", "due_date": "2026-12-15" }
```
```json
{ "type": "pembelian baru", "supplier_id": "LBL-002", "song_id": "TRK-0005", "assigned_to": "EMP-011", "due_date": "2026-12-15" }
```
`assigned_to` boleh ID akun (`USR-002`) atau ID pegawai HRM (`EMP-011`). Untuk perpanjangan, pemasok & lagu diambil dari kontrak.
Response `201`:
```json
{ "status": "sukses", "pesan": "Negosiasi NEG-0002 dibuat dan ditugaskan ke Dimas Pratama",
  "data": { "id": "NEG-0002", "type": "perpanjangan", "license_id": "LIC-003", "supplier_id": "LBL-003",
            "song_id": null, "assigned_by": "USR-001", "assigned_to": "USR-002", "due_date": "2026-12-15",
            "status": "ditugaskan", "supplier_name": "Sora Sound Label", "assigned_to_name": "Dimas Pratama",
            "assigned_to_employee_id": "EMP-011", "…": "…" } }
```
| Kondisi | Kode |
|---|---|
| `type` salah, `license_id` kosong untuk perpanjangan, tenggat lampau | 422 |
| `assigned_to` bukan pegawai aktif yang punya akun SCM | 422 |
| Kontrak sudah punya negosiasi aktif | 409 |
| Pegawai berstatus **cuti** di HRM | 409 — `"Kartika Dewi (EMP-010) sedang cuti menurut HRM, pilih pegawai lain"` |
| HRM tidak dapat dihubungi saat cek cuti | 502 — `"Status cuti pegawai tidak dapat diperiksa karena HRM tidak dapat dihubungi (...)"` |

**Kirim hasil** — `POST /api/negotiations/{id}/result`
```json
{ "hasil": "sepakat", "proposed_start_date": "2026-12-24", "proposed_end_date": "2027-12-24",
  "proposed_territories": "ID,MY", "proposed_rate": 58, "license_fee": 15000000,
  "result_notes": "Pemasok setuju dengan kenaikan tarif" }
```
```json
{ "hasil": "gagal", "result_notes": "Pemasok tidak bersedia memperpanjang" }
```
Untuk perpanjangan, field usulan yang kosong diisi dari kontrak lama (mulai = sehari setelah kontrak lama berakhir,
wilayah & tarif sama). Usulan divalidasi dengan aturan kontrak (tanggal, tarif, wilayah ISO-2/WW, tidak tumpang tindih).
`result_notes` wajib untuk hasil `gagal`. Hasil `sepakat` → `menunggu persetujuan`; `gagal` → `gagal`.

**Setujui** — `POST /api/negotiations/{id}/approve` (tanpa body). Dalam satu transaksi: kontrak baru dibuat di
`licenses` (kontrak lama **tidak diubah**; notes `"Perpanjangan LIC-003 (NEG-0002)"`), negosiasi `berhasil` dengan
`result_license_id`, dan bila `license_fee > 0` dibuat `license_purchases` berstatus `belum diajukan`.

**Tugas di HRM (HRM memilih pengerja).** Sesuai kesepakatan dengan HRM, saat negosiasi dibuat SCM mengirim tugas
ke HRM, dan **HRM yang memilih pegawainya** (karyawan LIS aktif dengan tugas terbuka paling sedikit; manager dan
pegawai cuti tidak pernah dipilih). Negosiasi lalu ditugaskan ke akun SCM milik karyawan tersebut; field
`assigned_to` dari Manager diabaikan selama `HRM_TASK_PATH` diisi:
```json
POST {HRM_BASE_URL}/v1/tugas
{ "ref": "NEG-0003", "dari": "scm", "divisi": "LIS", "tenggat": "2026-12-17",
  "judul": "Negosiasi perpanjangan kontrak LIC-003 (Sora Sound Label)" }
```
- `tugas_id` dan karyawan pilihan HRM disimpan (`hrm_task_id`, `hrm_task_employee_id`); detail negosiasi
  menampilkan status tugas live dari `GET /v1/tugas/{id}`.
- HRM tidak dapat dihubungi / divisi LIS tidak punya pegawai aktif → `502`, negosiasi **tidak** dibuat.
- Karyawan pilihan HRM belum punya akun pegawai SCM yang aktif → `409`; tugas di HRM langsung dibatalkan
  (`selesai`, `hasil: dibatalkan`) agar tidak menggantung. Hubungkan akun lewat `DEMO_HRM_IDS`.
- Jika `ref` sudah dipakai tugas lama di HRM (mis. hanya SCM yang di-reset), SCM mencoba ulang dengan
  `NEG-xxxx-2`, `-3`, dst.
- Status tugas dimajukan SCM lewat `PUT {HRM_BASE_URL}/v1/tugas/{id}/status` (`HRM_TASK_STATUS_PATH`):
  Mulai → `dikerjakan`; disetujui → `selesai` (`hasil: berhasil`, `catatan: "Kontrak baru LIC-…"`); hasil gagal →
  `selesai` (`hasil: gagal`); dibatalkan → `selesai` (`hasil: dibatalkan`). Jawaban `409` (status sama/mundur)
  dianggap berhasil. Langkah ini tidak menggagalkan alur negosiasi; error disimpan di `hrm_task_error`.
- Jika sinkron gagal (mis. HRM offline), Manager menekan **Kirim ulang ke HRM** di detail negosiasi
  (`POST /api/negotiations/{id}/hrm-sync`): SCM mencatat tugas bila belum ada, lalu mengirim status yang sesuai
  dengan status negosiasi saat ini. Berhasil → `200` dan error dibersihkan; HRM masih gagal → `502`.
- Tombol status untuk tugas dari SCM sudah dihilangkan di HRM, jadi status hanya berubah lewat SCM.
- Jika `HRM_TASK_PATH` dikosongkan, Manager SCM memilih pegawai sendiri (cek cuti lewat `GET /v1/karyawan`).
```json
{ "status": "sukses", "pesan": "Negosiasi NEG-0002 disetujui, kontrak baru LIC-008 dibuat dan tagihan pembelian lisensi BLI-0001 disiapkan",
  "data": { "id": "NEG-0002", "status": "berhasil", "result_license_id": "LIC-008",
            "purchase_id": "BLI-0001", "purchase_status": "belum diajukan", "…": "…" } }
```

### 5.3 Pegawai HRM & permintaan lisensi CRM (Manager)
`GET /api/employees` — proxy ke `GET {HRM}{HRM_EMPLOYEE_PATH}?divisi=LIS`, ditandai cuti & dicocokkan dengan akun SCM:
```json
{ "status": "sukses", "pesan": "Berhasil", "total": 4, "jumlah_cuti": 1,
  "data": [
    { "id_pegawai": "EMP-011", "nama": "Dimas Pratama", "jabatan": "Pegawai", "divisi": "LIS", "status": "aktif",
      "cuti": false, "id_user": "USR-002", "username": "sinta", "peran_scm": "pegawai",
      "punya_akun": true, "bisa_ditugaskan": true },
    { "id_pegawai": "EMP-010", "nama": "Kartika Dewi", "jabatan": "Pegawai", "divisi": "LIS", "status": "cuti",
      "cuti": true, "id_user": "USR-003", "username": "budi", "peran_scm": "pegawai",
      "punya_akun": true, "bisa_ditugaskan": false }
  ] }
```
HRM gagal → `502`.

`GET /api/license-demand` — proxy ke `GET {CRM}{CRM_DEMAND_PATH}` (opsional):
```json
{ "status": "sukses", "pesan": "Berhasil", "total": 2,
  "data": [ { "judul": "Cahaya Timur", "artis": "Bima Sakti", "jumlah_permintaan": 1840, "negara": "ID" },
            { "judul": "Lagu Rantau", "artis": "Ombak Selatan", "jumlah_permintaan": 960, "negara": "MY" } ] }
```
Jika CRM tidak tersedia tetap sukses: `{ "status": "sukses", "pesan": "data CRM belum tersedia", "data": [], "total": 0 }`.
Jika `CRM_DEMAND_PATH` dikosongkan, CRM tidak dipanggil sama sekali:
`{ "status": "sukses", "pesan": "Data permintaan lisensi CRM tidak diaktifkan", "data": [], "total": 0, "aktif": false }`.

### 5.4 Pembelian lisensi
| Metode | Endpoint | Akses | Keterangan |
|---|---|---|---|
| GET | `/api/license-purchases` | semua | Filter `status`, `supplier_id` + `ringkasan` per status |
| GET | `/api/license-purchases/{id}` | semua | Detail |
| GET | `/api/license-purchases/{id}/pdf` | semua | PDF dari Keuangan (lihat 5.4a) |
| POST | `/api/license-purchases/{id}/submit` | manager | Ajukan / kirim ulang ke Keuangan |
| POST | `/api/license-purchases/submit-pending` | manager | Ajukan semua yang `belum diajukan`/`gagal kirim`/`ditolak` |

### 5.4a Unduh PDF tagihan dari Keuangan
Tombol **Unduh PDF** di halaman Royalti dan Pembelian lisensi (tabel dan rincian) untuk tagihan berstatus
`diajukan`, `diproses`, atau `dibayar`. SCM mengambil file dari Keuangan dengan login yang sama seperti
pengajuan tagihan (OAuth / token), lalu meneruskannya ke browser:

| Endpoint SCM | Diteruskan ke Keuangan |
|---|---|
| `GET /api/royalties/{id}/pdf` | `GET {KEUANGAN_BASE_URL}{KEUANGAN_ROYALTY_PATH}/{id}/pdf` |
| `GET /api/license-purchases/{id}/pdf` | `GET {KEUANGAN_BASE_URL}{KEUANGAN_LICENSE_PATH}/{id}/pdf` |

- Isi PDF dari Keuangan: **voucher utang** sebelum dibayar, **bukti pembayaran** setelah dibayar.
- `200` file PDF (`attachment`); tambah `?lihat=1` untuk membuka di browser (`inline`).
- `409` tagihan belum diajukan / gagal kirim; `404` data tidak ada di SCM; `502` Keuangan menolak atau
  tidak dapat dihubungi (pesan error Keuangan ikut ditampilkan).
- Setiap unduhan tercatat di Log API (tanpa isi file).

### 5.5 Cuti (HRM) & gaji (Keuangan)
SCM **tidak menyimpan** data cuti/gaji. Semua memakai `hrm_employee_id` pengguna yang login; sistem tujuan gagal → `502`.

| Metode | Endpoint | Diteruskan ke |
|---|---|---|
| GET | `/api/leave` | `GET {HRM}{HRM_LEAVE_PATH}?id_pegawai=EMP-011` |
| POST | `/api/leave` | `POST {HRM}{HRM_LEAVE_PATH}` |
| GET | `/api/payroll` | `GET {KEUANGAN}{KEUANGAN_PAYROLL_PATH}?id_pegawai=EMP-011` |
| GET | `/api/payroll/{periode}/pdf` | `GET {KEUANGAN}{KEUANGAN_PAYSLIP_PATH}?id_pegawai=EMP-011&periode=2026-11` (slip gaji PDF) |

`POST /api/leave` (`jenis_cuti`: tahunan/sakit/penting/melahirkan/lainnya; `tanggal_selesai ≥ tanggal_mulai`):
```json
{ "jenis_cuti": "tahunan", "tanggal_mulai": "2026-12-20", "tanggal_selesai": "2026-12-22", "alasan": "Liburan keluarga" }
```
Payload yang dikirim SCM ke HRM:
```json
{ "sumber": "SCM", "id_pegawai": "EMP-011", "jenis_cuti": "tahunan",
  "tanggal_mulai": "2026-12-20", "tanggal_selesai": "2026-12-22", "alasan": "Liburan keluarga" }
```
Respons HRM yang diharapkan: `{ "id_cuti": "CUTI-0001", "status": "diajukan" }` (boleh di dalam `data`).

`GET /api/payroll`:
```json
{ "status": "sukses", "pesan": "Berhasil", "id_pegawai": "EMP-011", "total": 3,
  "data": [ { "periode": "2026-11", "gaji_pokok": 8000000.0, "tunjangan": 1500000.0, "potongan": 420000.0,
              "total": 9080000.0, "status_bayar": "dibayar" } ] }
```
Parser respons HRM/Keuangan/CRM toleran: daftar boleh di root, di `data`, atau di key seperti `pegawai`/`cuti`/`gaji`.

`GET /api/payroll/{periode}/pdf` — **slip gaji pribadi PDF** dari Keuangan (tombol **Unduh slip (PDF)** / **Lihat**
di setiap baris Gaji Saya). Isinya nama, ID pegawai, divisi, periode, gaji pokok, tunjangan (termasuk bonus KPI dari
HRM), potongan, total diterima, dan status/tanggal bayar.
- `id_pegawai` **selalu** diambil dari akun yang login, sehingga pegawai hanya bisa mengunduh slip miliknya.
- `200` file `slip-gaji-EMP-011-2026-11.pdf` (`attachment`); `?lihat=1` untuk membuka di browser.
- `400` periode bukan `YYYY-MM`; `404` slip belum ada di Keuangan (slip dibuat setelah HRM mengirim penggajian);
  `422` akun belum punya `hrm_employee_id`; `502` Keuangan menolak / tidak dapat dihubungi.

### 5.6 Notifikasi
| Metode | Endpoint | Keterangan |
|---|---|---|
| GET | `/api/notifications` | 30 notifikasi terbaru pengguna + `belum_dibaca` |
| POST | `/api/notifications/{id}/read` | Tandai dibaca |
| POST | `/api/notifications/read-all` | Tandai semua dibaca |
| GET | `/api/licenses/notifications` | Kontrak hampir habis / kedaluwarsa yang belum punya negosiasi aktif/berhasil |

Jenis: `kontrak hampir habis`, `kontrak kedaluwarsa` (untuk Manager, dibuat setiap status kontrak dihitung ulang),
`tugas negosiasi` (ke pegawai saat ditugaskan), `hasil negosiasi` (ke Manager saat hasil dikirim, ke pegawai saat
disetujui/ditolak), `info` (pembatalan). Notifikasi kontrak hilang setelah kontrak punya negosiasi aktif/berhasil dan
muncul lagi jika negosiasinya gagal/dibatalkan.

### 5.7 Endpoint master data & lainnya

| Metode | Endpoint | Keterangan |
|---|---|---|
| GET | `/api/dashboard?negara=ID` | Ringkasan dashboard |
| GET | `/api/connections` | Status koneksi CRM/HRM/Keuangan |
| GET/POST | `/api/suppliers` | List (`q`, `status`) / tambah |
| GET/PUT/DELETE | `/api/suppliers/{id}` | Detail / ubah / hapus |
| GET/POST | `/api/songs` | List (`q`, `supplier_id`, `negara`, `tersedia=ya/tidak`) / tambah |
| GET/PUT/DELETE | `/api/songs/{id}` | Detail / ubah / hapus |
| GET | `/api/songs/{id}/availability?negara=ID` | Cek ketersediaan |
| GET/POST | `/api/licenses` | List (`q`, `status`, `supplier_id`) / tambah |
| GET/PUT/DELETE | `/api/licenses/{id}` | Detail / ubah / hapus |
| GET | `/api/licenses/notifications` | Lihat 5.6 |
| GET | `/api/royalties` | List (`period`, `status`, `supplier_id`) + ringkasan |
| GET | `/api/royalties/{id}/pdf` | PDF voucher utang / bukti pembayaran dari Keuangan (lihat 5.4a) |
| POST | `/api/royalties/{id}/submit` | Ajukan / kirim ulang ke Keuangan |
| POST | `/api/royalties/submit-pending` | Ajukan semua yang belum/gagal |
| GET | `/api/playbacks` | Data rekap pemutaran mentah |
| GET/DELETE | `/api/logs` | Log API (`direction`, `system`, `errors=1`, `limit`) / bersihkan (Manager) |

Tambah/ubah/hapus pemasok, lagu, kontrak serta ajukan royalti hanya untuk Manager (Pegawai → `403`).

Contoh body tambah pemasok:
```json
{ "name": "Label Baru", "address": "Jl. Contoh No. 1", "bank_name": "BCA",
  "account_number": "9876543210", "account_holder": "PT Label Baru",
  "contact_email": "a@b.example", "status": "aktif" }
```
Contoh body tambah lagu:
```json
{ "title": "Judul", "artist": "Artis", "supplier_id": "LBL-001", "album": "Album",
  "genre": "Pop", "duration_sec": 210, "release_year": 2026, "isrc": "IDNR02600099" }
```
Contoh body tambah kontrak (`song_id` kosong = semua lagu pemasok; `territories` ISO-2 dipisah koma atau `WW`):
```json
{ "supplier_id": "LBL-003", "song_id": "", "start_date": "2026-12-11", "end_date": "2027-12-10",
  "territories": "ID,MY", "royalty_rate": 55, "notes": "Perpanjangan LIC-003" }
```

Validasi yang diterapkan: field wajib, panjang maksimal, format email, nomor rekening angka, ISRC 12 karakter,
tanggal `YYYY-MM-DD` dan `berakhir > mulai`, tarif `0 < tarif ≤ 100.000`, kode negara ISO-2, nama pemasok unik,
judul+artis unik, ISRC unik, kontrak tidak boleh tumpang tindih (pemasok + cakupan lagu + wilayah + tanggal),
rekap tidak boleh ganda (periode + lagu + negara), data yang sudah dipakai tidak dapat dihapus (FK RESTRICT).

---

## 6. Mock API (aktif jika `MOCK_MODE=true`)
Mock hanya untuk uji internal, data cuti & tagihan disimpan di memori (hilang saat server restart).

| Metode | Endpoint | Fungsi |
|---|---|---|
| GET | `/mock/{crm,hrm,keuangan}/health` | Health mock |
| POST | `/mock/crm/kirim-rekap` | Mock CRM mengirim rekap ke `POST /v1/pemutaran/rekap` (HTTP sungguhan) |
| GET | `/mock/crm/v1/permintaan-lisensi` | Contoh data permintaan lisensi |
| GET | `/mock/hrm/v1/karyawan?divisi=LIS` (alias `/v1/pegawai`) | Divisi LIS seperti HRM asli: EMP-012 Licensing Manager, EMP-011 aktif, **EMP-010 cuti** |
| POST / GET | `/mock/hrm/v1/tugas`, `/mock/hrm/v1/tugas/{id}` | Tugas seperti HRM asli (pilih karyawan aktif dengan tugas terbuka paling sedikit) |
| PUT | `/mock/hrm/v1/tugas/{id}/status` | Endpoint usulan untuk HRM: status hanya maju `baru → dikerjakan → selesai` |
| POST / GET | `/mock/hrm/v1/cuti` | Terima pengajuan cuti (status awal `diajukan`) / riwayat (`?id_pegawai=`) |
| POST | `/mock/hrm/cuti/{id}/putuskan?status=disetujui\|ditolak` | Simulasi keputusan cuti oleh HRM |
| POST / GET | `/mock/keuangan/v1/royalti` | Terima / lihat tagihan royalti dari SCM |
| POST | `/mock/keuangan/bayar/{id}` | Mock Keuangan memanggil `PUT /v1/royalti/{id}/status` |
| POST / GET | `/mock/keuangan/v1/pembelian-lisensi` | Terima / lihat tagihan pembelian lisensi |
| POST | `/mock/keuangan/bayar-lisensi/{id}` | Mock Keuangan memanggil `PUT /v1/pembelian-lisensi/{id}/status` |
| GET | `/mock/keuangan/v1/gaji?id_pegawai=EMP-011` | Gaji 3 periode terakhir (angka contoh) |
| GET | `/mock/keuangan/v1/gaji/pdf?id_pegawai=EMP-011&periode=…` | Slip gaji PDF contoh (periode terbaru jika kosong) |
| GET | `/mock/keuangan/v1/royalti/{id}/pdf`, `/mock/keuangan/v1/pembelian-lisensi/{id}/pdf` | PDF contoh: voucher utang, atau bukti pembayaran setelah simulasi bayar |
| POST | `/mock/{hrm,keuangan}/fail?on=1` | Mode gagal (respons 503) untuk semua endpoint mock sistem tsb; `on=0` untuk normal |
