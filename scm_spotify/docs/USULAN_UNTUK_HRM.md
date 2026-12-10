# Untuk kelompok HRM: alur tugas negosiasi SCM ↔ HRM

Dari kelompok SCM, 10 Desember 2026.

Saat ini SCM dan HRM sama-sama punya alur untuk pekerjaan yang sama, yaitu menugaskan karyawan LIS untuk menegosiasikan kontrak lisensi. Masing-masing juga punya tahap "selesai" sendiri. Dokumen ini mengusulkan pembagian peran supaya kedua sistem tidak saling bertabrakan, lalu ada tiga hal yang perlu kita sepakati bersama.

## Yang sudah jalan

- `POST /oauth/token` dengan client `scm` berhasil.
- `GET /v1/karyawan?divisi=LIS` dipakai SCM untuk daftar pegawai dan cek cuti saat menugaskan negosiasi.
- `POST /v1/cuti` dan `GET /v1/cuti?id_pegawai=` dipakai menu Cuti di SCM. Keputusan cuti tetap oleh petugas HR di HRM.
- Akun SCM sudah dihubungkan ke karyawan LIS: EMP-012 (manager di SCM), EMP-011, dan EMP-010.

## Status: sudah disepakati dan diimplementasikan

HRM sudah menjawab (dokumen "Untuk SCM - Status Tugas HRM", 10 Desember 2026), dan SCM sudah menyesuaikan:

| No | Kesepakatan | Implementasi di SCM |
|---|---|---|
| 1 | **HRM memilih pengerja** | Saat negosiasi dibuat, SCM mengirim `POST /v1/tugas` lalu menugaskan negosiasi ke akun SCM milik `karyawan_id` dari jawaban HRM. Form "Buat negosiasi" tidak lagi menampilkan pilihan pegawai. Kalau HRM tidak bisa dihubungi, negosiasi tidak dibuat (502). Kalau karyawan pilihan HRM belum punya akun pegawai SCM, tugasnya langsung dibatalkan di HRM dan negosiasi tidak dibuat (409). |
| 2 | **Status otomatis dari SCM** (usulan A) | `HRM_TASK_STATUS_PATH=/v1/tugas/{id}/status` (sekarang juga nilai bawaan). Mulai → `dikerjakan`; disetujui → `selesai`/`berhasil` dengan catatan "Kontrak baru LIC-…"; hasil gagal → `selesai`/`gagal`; dibatalkan → `selesai`/`dibatalkan`. Jawaban 409 dianggap berhasil. |
| 3 | **Manager LIS dikecualikan di HRM** | Tidak perlu perubahan di SCM. Mock HRM di SCM juga meniru aturan ini. |

Catatan tambahan:
- Kalau `ref` NEG-xxxx sudah dipakai tugas lama di HRM (misalnya hanya SCM yang di-reset), SCM mencoba ulang dengan `NEG-xxxx-2`, `-3`, dan seterusnya. Untuk demo, sebaiknya SCM dan HRM di-reset bersamaan.
- Isi dokumen di bawah ini adalah usulan awal, disimpan sebagai riwayat.

## Masalahnya

| Keputusan | Di SCM sekarang | Di HRM sekarang |
|---|---|---|
| Siapa yang mengerjakan negosiasi | Manager SCM memilih pegawai | `POST /v1/tugas` memilih otomatis (beban paling sedikit) |
| Kapan pekerjaan selesai | Manager SCM klik **Setujui** / pegawai kirim hasil **gagal** | Petugas HR klik **selesai** di halaman Tugas |
| Hasil negosiasi (kontrak baru) | Manager SCM | – |
| Cuti disetujui atau tidak | – (SCM hanya mengajukan) | Petugas HR |

Sebelum update di atas, SCM belum memanggil `POST /v1/tugas`, sehingga tugas negosiasi tidak tercatat di HRM dan KPI/bonus karyawan LIS tidak terhitung. Sekarang tugasnya sudah tercatat, tapi selama nomor 1 dan 3 belum disepakati, masih bisa terjadi:
- HRM menugaskan EMP-011, sementara Manager SCM menugaskan EMP-010.
- Negosiasi sudah **berhasil** di SCM, tapi tugasnya masih `baru` di HRM, sehingga KPI tidak tercatat.
- HRM memilih **EMP-012 (Licensing Manager)** sebagai pengerja. Padahal di SCM, EMP-012 adalah manager yang menyetujui hasil negosiasi, jadi dia akan menyetujui pekerjaannya sendiri.

## Usulan pembagian peran

Prinsipnya: setiap keputusan punya satu pemilik.
- **HRM memutuskan soal orang:** siapa yang mengerjakan, status cuti, dan KPI.
- **SCM memutuskan soal kontrak:** isi negosiasi dan persetujuan hasilnya oleh manager.

```
Manager SCM: Buat negosiasi
   │  SCM → HRM  POST /v1/tugas
   ▼
HRM memilih karyawan LIS ──► SCM menugaskan negosiasi ke akun dengan karyawan_id itu
   │
Pegawai (di SCM): Mulai          ──► SCM → HRM  status "dikerjakan"   (usulan A)
Pegawai (di SCM): Kirim hasil
Manager SCM: Setujui / Tolak     (khusus kontrak, tetap di SCM)
   │
Negosiasi berhasil / gagal / dibatalkan ──► SCM → HRM  status "selesai"  (usulan A)
                                            atau petugas HR klik "selesai" (usulan B)
```

### Kiriman SCM ke `POST /v1/tugas` (tidak ada perubahan di HRM)

```json
{
  "ref": "NEG-0003",
  "dari": "scm",
  "divisi": "LIS",
  "tenggat": "2026-12-17",
  "judul": "Negosiasi perpanjangan kontrak LIC-003 (Sora Sound Label)"
}
```
- `ref` memakai nomor negosiasi SCM. Kalau SCM mengirim ulang dan mendapat 409, `tugas_id` lama dibaca dari jawaban dan dianggap berhasil.
- SCM membaca `karyawan_id` dari jawaban 201, lalu menugaskan negosiasi ke akun SCM yang terhubung dengan karyawan itu.

## Yang perlu disepakati

### 1. Siapa yang memilih pengerja?
- **Usulan kami: HRM**, sesuai Grand Design dan kode `buat_tugas` sekarang. Manager SCM tidak lagi memilih pegawai.
- Alternatif: Manager SCM memilih, lalu mengirim `karyawan_id` di `POST /v1/tugas`. Ini butuh field opsional baru di HRM.

### 2. Bagaimana tugas menjadi `selesai` di HRM?
- **Usulan A (kami sarankan): otomatis dari SCM.** HRM menambah satu endpoint:
  ```
  PUT /v1/tugas/{tugas_id}/status        (khusus client yang membuat tugas, misalnya scm)
  { "status": "dikerjakan" }                                    → saat pegawai klik Mulai di SCM
  { "status": "selesai", "hasil": "berhasil", "catatan": "LIC-009" }  → saat Manager SCM menyetujui
  { "status": "selesai", "hasil": "gagal",    "catatan": "..." }      → saat pegawai kirim hasil gagal
  { "status": "selesai", "hasil": "dibatalkan" }                      → saat Manager SCM membatalkan
  ```
  - Status tetap hanya maju (`baru` → `dikerjakan` → `selesai`), sama seperti `majukan_status`. Kalau SCM langsung mengirim `selesai`, langkah `dikerjakan` boleh dilewati.
  - Jawaban: 200 berisi status baru; 404 kalau tugas tidak ada; 409 kalau tugas sudah `selesai`, dan jawaban 409 dianggap SCM sebagai berhasil (idempoten).
  - Boleh juga HRM tidak menghitung `hasil: "dibatalkan"` ke KPI.
  - Keuntungannya, petugas HR tidak perlu klik apa pun, dan KPI selalu sama dengan kenyataan di SCM.
- **Usulan B: manual di HRM.** Petugas HR tetap klik "selesai" di halaman Tugas, dan SCM hanya menampilkan statusnya lewat `GET /v1/tugas/{id}`. HRM tidak perlu diubah, tapi status bisa tertinggal kalau lupa diklik.

### 3. Apakah manager LIS dikecualikan?
EMP-012 adalah Licensing Manager. Di SCM, dia yang menyetujui hasil negosiasi, jadi sebaiknya dia tidak terpilih sebagai pengerja. Pilihannya:
- HRM tidak memilih karyawan berjabatan manager untuk tugas dari `scm`; **atau**
- `POST /v1/tugas` menerima field opsional, misalnya `"kecualikan": ["EMP-012"]`.

## Setelah disepakati

Kalau usulan 1 (HRM yang memilih) dan usulan A (otomatis) disetujui, perubahan di sisi HRM hanya:
1. Endpoint `PUT /v1/tugas/{id}/status`.
2. Pengecualian manager LIS dari pemilihan pengerja.

Bagian SCM sudah siap: `POST /v1/tugas` sudah dikirim saat negosiasi dibuat, dan pengiriman status saat negosiasi dimulai, disetujui, gagal, atau dibatalkan tinggal diaktifkan begitu endpoint HRM tersedia. Kalau HRM yang memilih pengerja (usulan 1), SCM akan menugaskan negosiasi ke karyawan pilihan HRM.

Mohon kabari pilihan untuk nomor 1–3. Kalau ada format yang ingin diubah (nama field, kode status), kami ikuti.
