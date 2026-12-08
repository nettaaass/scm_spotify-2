# Dokumentasi API — SCM Spotify v1

**Base URL**
- Lokal: `http://127.0.0.1:5000`
- Publik: `https://<subdomain>.ngrok-free.app` (lihat README bagian Ngrok)

**Autentikasi** — semua endpoint `/v1/*` kecuali `/v1/health` wajib token (nilai `SCM_API_TOKEN` di `.env` SCM):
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
{ "status": "error", "kode": 422, "pesan": "…", "detail": { … } }
```

| Kode | Arti |
|---|---|
| 200 / 201 | Berhasil / data dibuat |
| 400 / 422 | Body tidak valid / validasi gagal |
| 401 | Token tidak ada / salah, atau belum login |
| 403 | Peran pengguna tidak diizinkan (mis. Pegawai mencoba menambah pemasok) |
| 404 | Data tidak ditemukan |
| 409 | Konflik: duplikat, status tidak mengizinkan, pegawai sedang cuti |
| 502 | Sistem tujuan (Keuangan/HRM) gagal dihubungi — bisa dikirim ulang |

---

## Ringkasan endpoint

| Arah | Metode | Endpoint | Fungsi |
|---|---|---|---|
| – | GET | `/v1/health` | Cek server SCM (tanpa token) |
| CRM → SCM | GET | `/v1/konten?negara=ID` | Katalog lagu + status ketersediaan |
| CRM → SCM | GET | `/v1/konten/{id}/ketersediaan?negara=ID` | Cek satu lagu boleh diputar atau tidak |
| CRM → SCM | POST | `/v1/pemutaran/rekap` | Kirim rekap jumlah pemutaran |
| Keuangan → SCM | GET | `/v1/pemasok/{id}` | Data pemasok + rekening |
| Keuangan → SCM | GET | `/v1/royalti/{id}` | Detail tagihan royalti |
| Keuangan → SCM | PUT | `/v1/royalti/{id}/status` | Update status pembayaran |
| SCM → Keuangan | POST | `/v1/royalti/{id}/ajukan` | Memicu SCM mengirim tagihan ke Keuangan |
| Keuangan → SCM | GET | `/v1/pembelian-lisensi/{id}` | Detail tagihan pembelian lisensi |
| Keuangan → SCM | PUT | `/v1/pembelian-lisensi/{id}/status` | Update status pembayaran pembelian lisensi |
| SCM → Keuangan | POST | `/v1/pembelian-lisensi/{id}/ajukan` | Memicu SCM mengirim tagihan pembelian lisensi |
| – | POST | `/v1/demo/reset` | Reset data demo (token atau login Manager) |

Endpoint yang **dipanggil SCM** di server kelompok lain (dapat diatur di `.env`):

| Tujuan | Metode | URL | Variabel `.env` |
|---|---|---|---|
| Keuangan | POST | `{KEUANGAN_BASE_URL}{KEUANGAN_ROYALTY_PATH}` (default `/v1/royalti`) | `KEUANGAN_BASE_URL`, `KEUANGAN_API_TOKEN` |
| Keuangan | POST | `{KEUANGAN_BASE_URL}{KEUANGAN_LICENSE_PATH}` (default `/v1/pembelian-lisensi`) | `KEUANGAN_LICENSE_PATH` |
| Keuangan | GET | `{KEUANGAN_BASE_URL}{KEUANGAN_PAYROLL_PATH}?id_pegawai=EMP-002` (default `/v1/gaji`) | `KEUANGAN_PAYROLL_PATH` |
| HRM | GET | `{HRM_BASE_URL}{HRM_EMPLOYEE_PATH}?divisi=SCM` (default `/v1/pegawai`) | `HRM_BASE_URL`, `HRM_API_TOKEN`, `HRM_DIVISION` |
| HRM | POST | `{HRM_BASE_URL}{HRM_LEAVE_PATH}` (default `/v1/cuti`) | `HRM_LEAVE_PATH` |
| HRM | GET | `{HRM_BASE_URL}{HRM_LEAVE_PATH}?id_pegawai=EMP-002` | `HRM_LEAVE_PATH` |
| CRM | GET | `{CRM_BASE_URL}{CRM_DEMAND_PATH}` (default `/v1/permintaan-lisensi`, opsional) | `CRM_BASE_URL`, `CRM_API_TOKEN` |
| Semua | GET | `{BASE_URL}/health` | `*_HEALTH_PATH` (untuk indikator koneksi) |

Semua panggilan keluar membawa header `Authorization: Bearer <token>`, `X-API-Key`, dan
`ngrok-skip-browser-warning: true`, serta tercatat di Log API (`api_logs`).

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
`POST /v1/pemutaran/rekap`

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
SCM memanggil `POST {KEUANGAN_BASE_URL}/v1/royalti` dengan header `Authorization: Bearer <KEUANGAN_API_TOKEN>`:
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
`Authorization: Bearer <KEUANGAN_API_TOKEN>`:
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
| POST | `/api/negotiations` | manager | Buat & tugaskan |
| GET | `/api/negotiations/{id}` | sesuai akses | Detail + `kontrak_lama`, `kontrak_hasil`, `pembelian_lisensi` |
| POST | `/api/negotiations/{id}/start` | pegawai pemilik | `ditugaskan → berlangsung` |
| POST | `/api/negotiations/{id}/result` | pegawai pemilik | Kirim hasil `sepakat` / `gagal` |
| POST | `/api/negotiations/{id}/approve` | manager | Buat kontrak baru (+ tagihan jika ada biaya) |
| POST | `/api/negotiations/{id}/reject` | manager | Body `{"alasan": "..."}` → kembali `berlangsung` |
| POST | `/api/negotiations/{id}/cancel` | manager | Body opsional `{"alasan": "..."}` → `dibatalkan` |

**Buat negosiasi** — `POST /api/negotiations`
```json
{ "type": "perpanjangan", "license_id": "LIC-003", "assigned_to": "USR-002", "due_date": "2026-12-15" }
```
```json
{ "type": "pembelian baru", "supplier_id": "LBL-002", "song_id": "TRK-0005", "assigned_to": "EMP-002", "due_date": "2026-12-15" }
```
`assigned_to` boleh ID akun (`USR-002`) atau ID pegawai HRM (`EMP-002`). Untuk perpanjangan, pemasok & lagu diambil dari kontrak.
Response `201`:
```json
{ "status": "sukses", "pesan": "Negosiasi NEG-0002 dibuat dan ditugaskan ke Sinta Maharani",
  "data": { "id": "NEG-0002", "type": "perpanjangan", "license_id": "LIC-003", "supplier_id": "LBL-003",
            "song_id": null, "assigned_by": "USR-001", "assigned_to": "USR-002", "due_date": "2026-12-15",
            "status": "ditugaskan", "supplier_name": "Sora Sound Label", "assigned_to_name": "Sinta Maharani",
            "assigned_to_employee_id": "EMP-002", "…": "…" } }
```
| Kondisi | Kode |
|---|---|
| `type` salah, `license_id` kosong untuk perpanjangan, tenggat lampau | 422 |
| `assigned_to` bukan pegawai aktif yang punya akun SCM | 422 |
| Kontrak sudah punya negosiasi aktif | 409 |
| Pegawai berstatus **cuti** di HRM | 409 — `"Budi Santoso (EMP-003) sedang cuti menurut HRM, pilih pegawai lain"` |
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
```json
{ "status": "sukses", "pesan": "Negosiasi NEG-0002 disetujui, kontrak baru LIC-008 dibuat dan tagihan pembelian lisensi BLI-0001 disiapkan",
  "data": { "id": "NEG-0002", "status": "berhasil", "result_license_id": "LIC-008",
            "purchase_id": "BLI-0001", "purchase_status": "belum diajukan", "…": "…" } }
```

### 5.3 Pegawai HRM & permintaan lisensi CRM (Manager)
`GET /api/employees` — proxy ke `GET {HRM}{HRM_EMPLOYEE_PATH}?divisi=SCM`, ditandai cuti & dicocokkan dengan akun SCM:
```json
{ "status": "sukses", "pesan": "Berhasil", "total": 4, "jumlah_cuti": 1,
  "data": [
    { "id_pegawai": "EMP-002", "nama": "Sinta Maharani", "jabatan": "Pegawai", "divisi": "SCM", "status": "aktif",
      "cuti": false, "id_user": "USR-002", "username": "sinta", "peran_scm": "pegawai",
      "punya_akun": true, "bisa_ditugaskan": true },
    { "id_pegawai": "EMP-003", "nama": "Budi Santoso", "jabatan": "Pegawai", "divisi": "SCM", "status": "cuti",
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

### 5.4 Pembelian lisensi
| Metode | Endpoint | Akses | Keterangan |
|---|---|---|---|
| GET | `/api/license-purchases` | semua | Filter `status`, `supplier_id` + `ringkasan` per status |
| GET | `/api/license-purchases/{id}` | semua | Detail |
| POST | `/api/license-purchases/{id}/submit` | manager | Ajukan / kirim ulang ke Keuangan |
| POST | `/api/license-purchases/submit-pending` | manager | Ajukan semua yang `belum diajukan`/`gagal kirim`/`ditolak` |

### 5.5 Cuti (HRM) & gaji (Keuangan)
SCM **tidak menyimpan** data cuti/gaji. Semua memakai `hrm_employee_id` pengguna yang login; sistem tujuan gagal → `502`.

| Metode | Endpoint | Diteruskan ke |
|---|---|---|
| GET | `/api/leave` | `GET {HRM}{HRM_LEAVE_PATH}?id_pegawai=EMP-002` |
| POST | `/api/leave` | `POST {HRM}{HRM_LEAVE_PATH}` |
| GET | `/api/payroll` | `GET {KEUANGAN}{KEUANGAN_PAYROLL_PATH}?id_pegawai=EMP-002` |

`POST /api/leave` (`jenis_cuti`: tahunan/sakit/penting/melahirkan/lainnya; `tanggal_selesai ≥ tanggal_mulai`):
```json
{ "jenis_cuti": "tahunan", "tanggal_mulai": "2026-12-20", "tanggal_selesai": "2026-12-22", "alasan": "Liburan keluarga" }
```
Payload yang dikirim SCM ke HRM:
```json
{ "sumber": "SCM", "id_pegawai": "EMP-002", "jenis_cuti": "tahunan",
  "tanggal_mulai": "2026-12-20", "tanggal_selesai": "2026-12-22", "alasan": "Liburan keluarga" }
```
Respons HRM yang diharapkan: `{ "id_cuti": "CUTI-0001", "status": "diajukan" }` (boleh di dalam `data`).

`GET /api/payroll`:
```json
{ "status": "sukses", "pesan": "Berhasil", "id_pegawai": "EMP-002", "total": 3,
  "data": [ { "periode": "2026-11", "gaji_pokok": 8000000.0, "tunjangan": 1500000.0, "potongan": 420000.0,
              "total": 9080000.0, "status_bayar": "dibayar" } ] }
```
Parser respons HRM/Keuangan/CRM toleran: daftar boleh di root, di `data`, atau di key seperti `pegawai`/`cuti`/`gaji`.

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
| GET | `/mock/hrm/v1/pegawai?divisi=SCM` | EMP-001 Manager, EMP-002 aktif, **EMP-003 cuti**, EMP-004 aktif tanpa akun SCM |
| POST / GET | `/mock/hrm/v1/cuti` | Terima pengajuan cuti (status awal `diajukan`) / riwayat (`?id_pegawai=`) |
| POST | `/mock/hrm/cuti/{id}/putuskan?status=disetujui\|ditolak` | Simulasi keputusan cuti oleh HRM |
| POST / GET | `/mock/keuangan/v1/royalti` | Terima / lihat tagihan royalti dari SCM |
| POST | `/mock/keuangan/bayar/{id}` | Mock Keuangan memanggil `PUT /v1/royalti/{id}/status` |
| POST / GET | `/mock/keuangan/v1/pembelian-lisensi` | Terima / lihat tagihan pembelian lisensi |
| POST | `/mock/keuangan/bayar-lisensi/{id}` | Mock Keuangan memanggil `PUT /v1/pembelian-lisensi/{id}/status` |
| GET | `/mock/keuangan/v1/gaji?id_pegawai=EMP-002` | Gaji 3 periode terakhir (angka contoh) |
| POST | `/mock/{hrm,keuangan}/fail?on=1` | Mode gagal (respons 503) untuk semua endpoint mock sistem tsb; `on=0` untuk normal |
