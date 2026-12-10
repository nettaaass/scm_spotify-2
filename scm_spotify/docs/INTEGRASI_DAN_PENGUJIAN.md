# Integrasi Antarsistem & Pengujian API

## A. Prinsip integrasi
- SCM, CRM, HRM, dan Keuangan masing-masing punya **server dan database sendiri**.
- Semua pertukaran data lewat **REST API JSON** — tidak ada yang membaca database kelompok lain.
- Setiap kelompok membagikan: **URL Ngrok**, **token API**, dan **dokumen format JSON**.
- SCM membagikan: URL Ngrok SCM, pasangan `client_id`/`client_secret` OAuth per kelompok (dari `SCM_CLIENTS`), dan `docs/API.md`.

### Checklist kesepakatan dengan kelompok lain
| Dengan | Yang perlu disepakati | Diatur di SCM lewat |
|---|---|---|
| CRM | Format rekap (`periode`, `items[].id_lagu/negara/jumlah_pemutaran`), jadwal kirim rekap, header `X-Client-System: CRM` | — (CRM memanggil SCM) |
| CRM (opsional) | Endpoint data permintaan lisensi `{judul, artis, jumlah_permintaan, negara}` | `CRM_BASE_URL`, `CRM_DEMAND_PATH`, `CRM_API_TOKEN`, fungsi `_norm_demand()` |
| Keuangan | URL + path penerima tagihan royalti & pembelian lisensi, token, nama field payload, field nomor tagihan, nilai status pembayaran; endpoint gaji per pegawai | `KEUANGAN_BASE_URL`, `KEUANGAN_ROYALTY_PATH`, `KEUANGAN_LICENSE_PATH`, `KEUANGAN_PAYROLL_PATH`, `KEUANGAN_API_TOKEN`, fungsi `build_finance_payload()`, `build_license_purchase_payload()`, `_norm_payroll()` |
| HRM | Endpoint daftar pegawai divisi LIS + status `aktif`/`cuti`, endpoint pengajuan & riwayat cuti, **ID pegawai** (`EMP-xxx`) yang dipakai di kolom `users.hrm_employee_id` | `HRM_BASE_URL`, `HRM_EMPLOYEE_PATH`, `HRM_LEAVE_PATH`, `HRM_DIVISION`, `HRM_API_TOKEN`, fungsi `_norm_employee()`, `_norm_leave()` |

Jika kelompok lain memakai nama field berbeda (mis. `amount` bukan `total_royalti`), ubah **hanya** fungsi
`build_*_payload()` / `_norm_*()` di `services/integration_service.py`. Parser respons sudah toleran: data boleh di
root, di dalam `data`, atau di key seperti `pegawai`/`cuti`/`gaji`. Logika lain tidak perlu disentuh.

---

## B. Skenario integrasi

### Skenario 1 — CRM mengambil katalog & cek ketersediaan
```
CRM ──GET /v1/konten?negara=ID──────────────────▶ SCM   (200, 20 lagu + tersedia true/false)
CRM ──GET /v1/konten/TRK-0017/ketersediaan?negara=ID▶ SCM (200, tersedia=false, kontrak kedaluwarsa)
CRM ──GET /v1/konten/TRK-0017/ketersediaan?negara=MY▶ SCM (200, tersedia=true, LIC-006)
```
Hasil yang diharapkan: CRM hanya memutar lagu dengan `tersedia=true`. Log API SCM mencatat `MASUK CRM → SCM`.

```bash
curl -H "Authorization: Bearer $TOKEN" -H "X-Client-System: CRM" "$SCM/v1/konten?negara=ID&hanya_tersedia=true"
```

### Skenario 2 — CRM mengirim rekap → SCM menghitung royalti
```
CRM ──POST /v1/pemutaran/rekap {periode, items}──▶ SCM
SCM: cari kontrak berlaku → tarif → royalti = putar × tarif → simpan playback_records + royalties
SCM ◀── 201 {diterima:[…ROY-xxxx…], ditolak:[…]}
```
```bash
curl -X POST "$SCM/v1/pemutaran/rekap" -H "Authorization: Bearer $TOKEN" -H "X-Client-System: CRM" \
  -H "Content-Type: application/json" \
  -d '{"periode":"2026-11","items":[{"id_lagu":"TRK-0002","negara":"ID","jumlah_pemutaran":10000}]}'
```
Hasil: royalti `10.000 × Rp50 = Rp500.000` berstatus `belum diajukan`. Kirim ulang data yang sama → `409 DUPLIKAT`.

### Skenario 3 — SCM mengajukan royalti ke Keuangan, Keuangan membayar
```
Dashboard [Ajukan] ─▶ SCM ──POST {KEUANGAN}/v1/royalti {pemasok, rincian, total}──▶ Keuangan
                     SCM ◀── 201 {id_tagihan: FIN-0001}          (status SCM: diajukan)
Keuangan memproses pembayaran (boleh GET /v1/pemasok/LBL-001 untuk data rekening)
Keuangan ──PUT /v1/royalti/ROY-0001/status {status: dibayar}──▶ SCM  (status SCM: dibayar)
```
Bukti: Log API berisi `KELUAR SCM → Keuangan 201` lalu `MASUK Keuangan → SCM 200`; halaman Royalti menampilkan *Dibayar* + referensi pembayaran.

### Skenario 4 — Kontrak hampir habis → negosiasi oleh pegawai SCM → pembelian lisensi
```
SCM: LIC-003 berakhir 15 hari lagi → status "hampir habis" → notifikasi lonceng untuk Manager
Manager [Buat negosiasi] ─▶ SCM ──GET {HRM}/v1/karyawan?divisi=LIS──▶ HRM   (cek EMP-011 tidak cuti)
                          SCM: NEG-0002 ditugaskan → notifikasi ke pegawai Sinta
Pegawai [Mulai] → [Kirim hasil sepakat, biaya Rp15.000.000] → menunggu persetujuan → notifikasi ke Manager
Manager [Setujui] → SCM membuat LIC-008 (mulai sehari setelah LIC-003) + BLI-0001 "belum diajukan"
Manager [Ajukan] ─▶ SCM ──POST {KEUANGAN}/v1/pembelian-lisensi {pemasok, kontrak, nominal}──▶ Keuangan
Keuangan ──PUT /v1/pembelian-lisensi/BLI-0001/status {status: dibayar}──▶ SCM
```
Jika pegawai yang dipilih **cuti** di HRM → `409`; jika HRM tidak dapat dihubungi saat cek → `502` (negosiasi tidak dibuat).

### Skenario 4b — Cuti & gaji pegawai SCM
```
Pegawai [Ajukan cuti] ─▶ SCM ──POST {HRM}/v1/cuti {sumber, id_pegawai, jenis_cuti, tanggal_mulai, tanggal_selesai, alasan}──▶ HRM
                        SCM ◀── 201 {id_cuti: CUTI-0001, status: diajukan}
Halaman Cuti      ─▶ SCM ──GET {HRM}/v1/cuti?id_pegawai=EMP-011──▶ HRM        (riwayat + status)
Halaman Gaji Saya ─▶ SCM ──GET {KEUANGAN}/v1/gaji?id_pegawai=EMP-011──▶ Keuangan
```
SCM tidak menyimpan data cuti/gaji; jika sistem tujuan gagal, halaman menampilkan pesan `502` yang jelas.

### Skenario 5 — Server tujuan mati → kirim ulang
1. Matikan server Keuangan (atau di mode mock: `POST /mock/keuangan/fail?on=1`).
2. Ajukan royalti → respons `502`, status royalti **gagal kirim**, Log API mencatat error.
3. Nyalakan kembali (`POST /mock/keuangan/fail?on=0`) → klik **Kirim ulang** → status **diajukan**.
Sama untuk pembelian lisensi (halaman **Pembelian lisensi** → **Kirim ulang**).

### Skenario 6 — Keamanan
- Request tanpa token → `401` dan tercatat di Log API.
- Token salah → `401`.
- `GET <ngrok-url>/database/scm.db` → `404` (database tidak diekspos).
- Login sebagai Pegawai lalu `POST /api/suppliers` atau `POST /api/royalties/{id}/submit` → `403`.

---

## C. Langkah integrasi nyata dengan kelompok lain
1. Jalankan SCM + Ngrok (README bagian 4). Catat URL, misal `https://scm-kelompok.ngrok-free.app`.
2. Isi `.env` SCM:
   ```
   PUBLIC_BASE_URL=https://scm-kelompok.ngrok-free.app
   MOCK_MODE=false
   KEUANGAN_BASE_URL=https://keuangan-kelompok.ngrok-free.app
   KEUANGAN_CLIENT_SECRET=<secret untuk client "scm" dari kelompok Keuangan>
   KEUANGAN_ROYALTY_PATH=/v1/royalti              # sesuaikan dengan endpoint Keuangan
   KEUANGAN_LICENSE_PATH=/v1/pembelian-lisensi
   KEUANGAN_PAYROLL_PATH=/v1/gaji
   HRM_BASE_URL=https://hrm-kelompok.ngrok-free.app
   HRM_CLIENT_SECRET=<secret untuk client "scm" dari kelompok HRM>
   HRM_EMPLOYEE_PATH=/v1/karyawan                 # sesuaikan dengan endpoint HRM
   HRM_LEAVE_PATH=/v1/cuti
   HRM_DIVISION=LIS
   CRM_BASE_URL=https://crm-kelompok.ngrok-free.app
   CRM_CLIENT_SECRET=<secret untuk client "scm" dari kelompok CRM>
   CRM_DEMAND_PATH=                               # kosongkan jika CRM tidak punya endpoint ini
   SCM_CLIENTS=crm:<secret>,hrm:<secret>,keuangan:<secret>   # secret yang SCM berikan ke kelompok lain
   ```
   Jika endpoint health / token kelompok lain berbeda, ubah `*_HEALTH_PATH` / `*_TOKEN_PATH`.
   Jika suatu kelompok belum memakai OAuth, kosongkan `*_CLIENT_SECRET` dan isi `*_API_TOKEN`.
3. Restart Flask. Indikator di header menjadi hijau jika server kelompok lain dapat dihubungi.
4. Bagikan URL SCM + pasangan `client_id`/`client_secret` milik masing-masing kelompok (dari `SCM_CLIENTS`).
5. Pastikan `users.hrm_employee_id` akun SCM sama dengan ID pegawai di HRM: isi `DEMO_HRM_IDS=<admin>,<sinta>,<budi>` di `.env`
   (default: EMP-012,EMP-011,EMP-010 = divisi LIS di HRM), lalu restart. Nilai ini juga dipakai saat Reset data demo.
6. Uji berpasangan: CRM (skenario 1–2), Keuangan (skenario 3–4), HRM (skenario 4 & 4b). Simpan tangkapan layar Log API sebagai bukti.
7. **Jangan** menyatakan integrasi berhasil sebelum Log API menunjukkan request dari/ke URL kelompok lain dengan status 2xx.

---

## D. Pengujian dengan Postman

### D.1 Impor
1. Buka Postman → **Import** → pilih `postman/SCM_Spotify.postman_collection.json` dan `postman/SCM_Spotify.postman_environment.json`.
2. Pilih environment **SCM Spotify - Lokal** (pojok kanan atas).
3. Isi variabel:
   - `base_url` → `http://127.0.0.1:5000` atau URL Ngrok
   - `token` → nilai `SCM_API_TOKEN` dari `.env`
4. Autentikasi sudah diatur di level koleksi (**Bearer Token = {{token}}**), jadi setiap request otomatis membawa token.

### D.2 Urutan uji yang disarankan
| Folder | Request | Hasil yang diharapkan |
|---|---|---|
| 0. Umum | Health check | 200 |
| 0. Umum | Tanpa token | 401 |
| 1. CRM → SCM | Katalog, cek ketersediaan | 200, `tersedia` sesuai kontrak |
| 1. CRM → SCM | Lagu tidak ada | 404 |
| 1. CRM → SCM | Kirim rekap | 201, royalti dihitung |
| 1. CRM → SCM | Kirim ulang rekap sama | 409 duplikat |
| 1. CRM → SCM | Rekap tidak valid | 422 |
| 2. Keuangan | Ambil pemasok, detail royalti | 200 |
| 2. Keuangan | SCM ajukan royalti | 200 (atau 409 jika sudah diajukan) |
| 2. Keuangan | Update status dibayar / status salah | 200 / 422 |
| 3. Negosiasi & HRM | Daftar pegawai HRM, buat negosiasi ke pegawai cuti / aktif | 200, 409 / 201 |
| 3. Negosiasi & HRM | Setujui saat masih ditugaskan | 409 (urutan status) |
| 3b. Pembelian lisensi | Detail, ajukan, update status | 200 / 404 jika belum ada BLI |
| 3c. Cuti & gaji | Ajukan cuti (valid / tanggal terbalik), riwayat, gaji | 201 / 422, 200, 200 |
| 4. CRUD | Tambah/ubah/hapus pemasok, lagu, kontrak | 201/200, validasi 422/409 |
| 5. Mock | Mode gagal, bayar, reset demo | sesuai skenario 5 |

Setiap request memiliki **Tests** otomatis (cek status code & format JSON). Jalankan seluruh koleksi lewat
**Run collection** setelah **Reset data demo** agar hasilnya konsisten.

### D.3 Membuat request manual
- Method & URL: `POST {{base_url}}/v1/pemutaran/rekap`
- Tab **Authorization**: *Inherit auth from parent* (atau Bearer Token `{{token}}`)
- Tab **Headers**: `X-Client-System: CRM`
- Tab **Body** → *raw* → *JSON*:
  ```json
  {"periode":"2026-11","items":[{"id_lagu":"TRK-0003","negara":"ID","jumlah_pemutaran":10000}]}
  ```

---

## E. Hasil uji fungsional (dijalankan sebelum diserahkan)
| No | Skenario | Hasil |
|---|---|---|
| 1 | Database & seed dibuat otomatis saat start pertama | ✅ |
| 2 | Login dari tabel `users` (hash), halaman tanpa login diarahkan ke /login | ✅ |
| 3 | Semua 10 halaman tampil untuk Manager & Pegawai | ✅ |
| 4 | CRUD pemasok/lagu/kontrak + validasi + duplikat ditolak | ✅ |
| 5 | Ketersediaan: TRK-0017 ID = tidak (LIC-005 kedaluwarsa), MY = ya (LIC-006) | ✅ |
| 6 | Rekap 10.000 × Rp50 = Rp500.000; kontrak khusus lagu diprioritaskan (TRK-0006 → Rp70) | ✅ |
| 7 | Rekap ganda → 409; lagu tanpa lisensi → ditolak `TIDAK_ADA_LISENSI` | ✅ |
| 8 | Ajukan ke Keuangan (mock) → diajukan; PUT status → dibayar | ✅ |
| 9 | Keuangan mode gagal → gagal kirim → kirim ulang → diajukan | ✅ |
| 10 | Lonceng Manager: LIC-003 hampir habis & LIC-005 kedaluwarsa | ✅ |
| 10a | EMP-010 cuti → tidak bisa dipilih; dipaksa lewat API → 409; HRM mati → 502 | ✅ |
| 10b | Negosiasi LIC-003 → pegawai mulai & kirim hasil (biaya Rp15 jt) → disetujui → LIC-008 mulai sehari setelah LIC-003, BLI-0001 belum diajukan, notifikasi LIC-003 hilang | ✅ |
| 10c | BLI-0001 diajukan → bayar-lisensi mock → dibayar; mode gagal → gagal kirim → kirim ulang berhasil | ✅ |
| 10d | Cuti pegawai → status diajukan; Gaji Saya menampilkan 3 periode mock | ✅ |
| 10e | Pegawai menambah pemasok / mengajukan royalti lewat API → 403 | ✅ |
| 11 | Request tanpa/salah token → 401 | ✅ |
| 12 | Log API mencatat masuk & keluar beserta status dan durasi | ✅ |
| 13 | Tampilan responsif di lebar 390 px (mobile) | ✅ |
