"""
routes/mock.py — MOCK API CRM, HRM, dan Keuangan untuk pengujian sebelum server
kelompok lain tersedia. Aktif hanya jika MOCK_MODE=true.

Mock ini BUKAN integrasi sungguhan. Ganti KEUANGAN_BASE_URL / HRM_BASE_URL /
CRM_BASE_URL di .env dengan URL Ngrok kelompok lain saat integrasi nyata.

Endpoint mock:
  GET  /mock/crm/health
  POST /mock/crm/kirim-rekap                 -> mock CRM mengirim rekap ke SCM (HTTP sungguhan ke /v1/pemutaran/rekap)
  GET  /mock/crm/v1/permintaan-lisensi       -> data permintaan lisensi dari pengguna (contoh)
  GET  /mock/hrm/health
  GET  /mock/hrm/v1/karyawan?divisi=LIS      -> pegawai divisi LIS (EMP-010 berstatus cuti; alias /v1/pegawai)
  POST /mock/hrm/v1/cuti                     -> menerima pengajuan cuti (status awal 'diajukan')
  GET  /mock/hrm/v1/cuti?id_pegawai=...      -> riwayat cuti
  POST /mock/hrm/cuti/<id>/putuskan?status=disetujui|ditolak  -> simulasi keputusan HRM
  GET  /mock/keuangan/health
  POST /mock/keuangan/v1/royalti             -> menerima tagihan royalti dari SCM
  GET  /mock/keuangan/v1/royalti             -> daftar tagihan royalti yang diterima
  POST /mock/keuangan/bayar/<id>             -> membayar royalti & memanggil PUT /v1/royalti/<id>/status di SCM
  POST /mock/keuangan/v1/pembelian-lisensi   -> menerima tagihan pembelian lisensi dari SCM
  GET  /mock/keuangan/v1/pembelian-lisensi   -> daftar tagihan pembelian lisensi yang diterima
  POST /mock/keuangan/bayar-lisensi/<id>     -> membayar & memanggil PUT /v1/pembelian-lisensi/<id>/status di SCM
  GET  /mock/keuangan/v1/gaji?id_pegawai=... -> slip gaji 3 periode terakhir
  POST /mock/<hrm|keuangan>/fail?on=1|0      -> mode gagal (semua endpoint mock sistem tsb membalas 503)
"""
import time
import uuid
from datetime import date, timedelta

import requests
from flask import Blueprint, current_app, jsonify, request

from routes.common import err, login_or_token_required, ok

bp = Blueprint("mock", __name__, url_prefix="/mock")

# Penyimpanan sementara di memori (hilang saat server restart) — cukup untuk simulasi
_STORE = {"cuti": [], "keuangan": {}, "keuangan_lisensi": {}, "tugas": []}


def reset_store():
    """Kosongkan data mock (dipanggil saat Reset data demo)."""
    _STORE["cuti"].clear(); _STORE["tugas"].clear()
    _STORE["keuangan"].clear(); _STORE["keuangan_lisensi"].clear()

# Pegawai divisi LIS (Lisensi Konten), sama dengan seed HRM kelompok besar. EMP-010 sedang cuti.
# Format mengikuti HRM asli (field karyawan_id).
_EMPLOYEES = [
    {"karyawan_id": "EMP-010", "nama": "Kartika Dewi", "jabatan": "Licensing Specialist", "divisi": "LIS", "status": "cuti"},
    {"karyawan_id": "EMP-011", "nama": "Dimas Pratama", "jabatan": "Licensing Specialist", "divisi": "LIS", "status": "aktif"},
    {"karyawan_id": "EMP-012", "nama": "Jihan Maharani", "jabatan": "Licensing Manager", "divisi": "LIS", "status": "aktif"},
]


def _employee_ids():
    return {e["karyawan_id"] for e in _EMPLOYEES}


def _down(system):
    return err(f"Mock {system.upper() if system == 'hrm' else system.capitalize()} sedang dalam mode gagal "
               "(simulasi server down)", 503)

# Mode gagal untuk menguji mekanisme kirim ulang: POST /mock/<sistem>/fail?on=1
_FAIL = {"hrm": False, "keuangan": False}


def _scm(method, path, json_body, system):
    cfg = current_app.config
    url = cfg["SCM_INTERNAL_URL"].rstrip("/") + path
    headers = {"Authorization": f"Bearer {cfg['SCM_API_TOKEN']}", "X-Client-System": system,
               "Content-Type": "application/json"}
    r = requests.request(method, url, json=json_body, headers=headers, timeout=cfg["HTTP_TIMEOUT"])
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, {"raw": r.text[:300]}


@bp.get("/<system>/health")
@bp.get("/<system>/v1/health", endpoint="health_v1")
def health(system):
    if system not in ("crm", "hrm", "keuangan"):
        return err("Sistem mock tidak dikenal", 404)
    return ok({"sistem": f"MOCK {system.upper()}", "mode": "mock"}, "Mock server aktif")


@bp.post("/<system>/fail")
@login_or_token_required
def toggle_fail(system):
    if system not in _FAIL:
        return err("Hanya untuk hrm atau keuangan", 404)
    _FAIL[system] = request.args.get("on", "1") in ("1", "true")
    return ok({"sistem": system, "mode_gagal": _FAIL[system]},
              f"Mock {system} {'akan MENOLAK' if _FAIL[system] else 'kembali MENERIMA'} request")


# ----------------------------------------------------------------- CRM
@bp.post("/crm/kirim-rekap")
@login_or_token_required
def crm_send_recap():
    body = request.get_json(silent=True) or {}
    payload = {
        "id_rekap": body.get("id_rekap") or f"CRM-{uuid.uuid4().hex[:8].upper()}",
        "periode": body.get("periode"),
        "items": body.get("items") or [],
    }
    try:
        code, resp = _scm("POST", "/v1/pemutaran/rekap", payload, "CRM")
    except requests.RequestException as e:
        return err(f"Mock CRM gagal menghubungi SCM: {e.__class__.__name__}", 502)
    return ok({"http_status_dari_scm": code, "respons_scm": resp, "payload_terkirim": payload},
              resp.get("pesan", "Rekap dikirim"), 200 if code < 400 else 207) if code < 500 else \
        err("SCM mengembalikan error", 502, resp)


@bp.get("/crm/v1/permintaan-lisensi")
def crm_demand():
    data = [
        {"judul": "Cahaya Timur", "artis": "Bima Sakti", "jumlah_permintaan": 1840, "negara": "ID"},
        {"judul": "Biru Samudra", "artis": "Dewa Laut", "jumlah_permintaan": 1215, "negara": "ID"},
        {"judul": "Lagu Rantau", "artis": "Ombak Selatan", "jumlah_permintaan": 960, "negara": "MY"},
        {"judul": "Gema Gunung", "artis": "Rinjani Folk", "jumlah_permintaan": 720, "negara": "SG"},
        {"judul": "Pagi di Ubud", "artis": "Kirana Trio", "jumlah_permintaan": 455, "negara": "ID"},
    ]
    return ok(data, total=len(data))


# ----------------------------------------------------------------- HRM
@bp.get("/hrm/v1/karyawan")
@bp.get("/hrm/v1/pegawai", endpoint="hrm_employees_legacy")
def hrm_employees():
    if _FAIL["hrm"]:
        return _down("hrm")
    div = (request.args.get("divisi") or "").strip().upper()
    data = [e for e in _EMPLOYEES if not div or e["divisi"].upper() == div]
    return ok(data, total=len(data))


@bp.post("/hrm/v1/cuti")
def hrm_leave_create():
    if _FAIL["hrm"]:
        return _down("hrm")
    data = request.get_json(silent=True)
    required = ("id_pegawai", "jenis_cuti", "tanggal_mulai", "tanggal_selesai")
    if not isinstance(data, dict) or any(not data.get(k) for k in required):
        return err("Payload cuti tidak valid: " + ", ".join(required) + " wajib", 422)
    if data["id_pegawai"] not in _employee_ids():
        return err(f"Pegawai {data['id_pegawai']} tidak terdaftar di HRM", 404)
    leave_id = f"CUTI-{len(_STORE['cuti']) + 1:04d}"
    rec = {"id_cuti": leave_id, "id_pegawai": data["id_pegawai"], "jenis_cuti": data["jenis_cuti"],
           "tanggal_mulai": data["tanggal_mulai"], "tanggal_selesai": data["tanggal_selesai"],
           "alasan": data.get("alasan", ""), "status": "diajukan",
           "diajukan_pada": time.strftime("%Y-%m-%d %H:%M:%S")}
    _STORE["cuti"].append(rec)
    return ok({"id_cuti": leave_id, "status": "diajukan"}, "Pengajuan cuti diterima HRM (mock)", 201)


@bp.get("/hrm/v1/cuti")
def hrm_leave_list():
    if _FAIL["hrm"]:
        return _down("hrm")
    emp = (request.args.get("id_pegawai") or "").strip()
    data = [c for c in _STORE["cuti"] if not emp or c["id_pegawai"] == emp]
    return ok(data, total=len(data))


@bp.post("/hrm/v1/tugas")
def hrm_task_create():
    """Meniru POST /v1/tugas HRM: pilih karyawan aktif (bukan manager) dengan tugas terbuka paling sedikit."""
    if _FAIL["hrm"]:
        return _down("hrm")
    data = request.get_json(silent=True)
    required = ("ref", "dari", "divisi", "tenggat", "judul")
    if not isinstance(data, dict) or any(not str(data.get(k) or "").strip() for k in required):
        return jsonify({"error": "Field wajib belum lengkap: " + ", ".join(required)}), 400
    old = next((t for t in _STORE["tugas"] if t["dari"] == data["dari"] and t["ref"] == data["ref"]), None)
    if old:
        return jsonify({"error": f"Tugas dengan ref {data['ref']} sudah tercatat", "tugas_id": old["tugas_id"]}), 409
    candidates = [e for e in _EMPLOYEES if e["divisi"] == data["divisi"] and e["status"] == "aktif"
                  and "manager" not in e["jabatan"].lower()]       # seperti HRM: manager tidak pernah ditunjuk
    if not candidates:
        return jsonify({"error": f"Divisi {data['divisi']} tidak memiliki karyawan aktif"}), 400
    load = lambda e: sum(1 for t in _STORE["tugas"] if t["karyawan_id"] == e["karyawan_id"] and t["status"] != "selesai")
    pick = min(candidates, key=lambda e: (load(e), e["karyawan_id"]))
    rec = {"tugas_id": f"TSK-{len(_STORE['tugas']) + 1:04d}", "ref": data["ref"], "dari": data["dari"],
           "divisi": data["divisi"], "judul": data["judul"], "tenggat": data["tenggat"], "status": "baru",
           "karyawan_id": pick["karyawan_id"], "nama_karyawan": pick["nama"]}
    _STORE["tugas"].append(rec)
    return jsonify({k: rec[k] for k in ("tugas_id", "karyawan_id", "nama_karyawan", "status")}), 201


@bp.get("/hrm/v1/tugas/<tugas_id>")
def hrm_task_get(tugas_id):
    if _FAIL["hrm"]:
        return _down("hrm")
    rec = next((t for t in _STORE["tugas"] if t["tugas_id"] == tugas_id), None)
    return (jsonify(rec), 200) if rec else (jsonify({"error": f"Tugas {tugas_id} tidak ditemukan"}), 404)


@bp.put("/hrm/v1/tugas/<tugas_id>/status")
def hrm_task_status(tugas_id):
    """Endpoint usulan (docs/USULAN_UNTUK_HRM.md): status hanya maju baru -> dikerjakan -> selesai."""
    if _FAIL["hrm"]:
        return _down("hrm")
    rec = next((t for t in _STORE["tugas"] if t["tugas_id"] == tugas_id), None)
    if not rec:
        return jsonify({"error": f"Tugas {tugas_id} tidak ditemukan"}), 404
    order = ["baru", "dikerjakan", "selesai"]
    new = str((request.get_json(silent=True) or {}).get("status") or "")
    if new not in order:
        return jsonify({"error": "status harus dikerjakan atau selesai"}), 400
    if order.index(new) <= order.index(rec["status"]):
        return jsonify({"error": f"Tugas {tugas_id} sudah berstatus {rec['status']}", "status": rec["status"]}), 409
    rec["status"] = new
    rec["hasil"] = (request.get_json(silent=True) or {}).get("hasil")
    return jsonify(rec), 200


@bp.post("/hrm/cuti/<leave_id>/putuskan")
@login_or_token_required
def hrm_leave_decide(leave_id):
    status = (request.args.get("status") or (request.get_json(silent=True) or {}).get("status") or "").lower()
    if status not in ("disetujui", "ditolak"):
        return err("Parameter status wajib 'disetujui' atau 'ditolak'", 422)
    rec = next((c for c in _STORE["cuti"] if c["id_cuti"] == leave_id), None)
    if not rec:
        return err(f"Cuti {leave_id} tidak ditemukan di mock HRM", 404)
    rec["status"] = status
    return ok(rec, f"Mock HRM: cuti {leave_id} -> {status}")


# ----------------------------------------------------------------- Keuangan
@bp.post("/keuangan/v1/royalti")
def fin_receive():
    if _FAIL["keuangan"]:
        return _down("keuangan")
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data.get("id_royalti") or not data.get("total_royalti"):
        return err("Payload tidak valid: id_royalti dan total_royalti wajib", 422)
    inv = f"FIN-{len(_STORE['keuangan']) + 1:04d}"
    _STORE["keuangan"][data["id_royalti"]] = {"id_tagihan": inv, "status": "diterima", **data}
    return ok({"id_tagihan": inv, "status": "diterima", "id_royalti": data["id_royalti"]},
              "Tagihan royalti diterima Keuangan (mock)", 201)


def _simple_pdf(lines):
    """PDF satu halaman berisi teks sederhana (cukup untuk mock, tanpa library tambahan)."""
    esc = lambda t: str(t).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").encode("latin-1", "replace").decode("latin-1")
    body = "BT /F1 12 Tf 56 780 Td 18 TL " + " ".join(f"({esc(t)}) Tj T*" for t in lines) + " ET"
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            f"<< /Length {len(body.encode('latin-1'))} >>\nstream\n{body}\nendstream"]
    out, offsets = "%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out.encode("latin-1")))
        out += f"{i} 0 obj\n{o}\nendobj\n"
    xref = len(out.encode("latin-1"))
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n" + "".join(f"{o:010d} 00000 n \n" for o in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    return out.encode("latin-1")


def _mock_finance_pdf(store, rec_id, kind, amount_key):
    """Meniru GET /v1/{royalti|pembelian-lisensi}/{id}/pdf Keuangan: voucher / bukti bayar."""
    if _FAIL["keuangan"]:
        return _down("keuangan")
    rec = _STORE[store].get(rec_id)
    if not rec:
        return jsonify({"error": f"{kind} {rec_id} tidak ditemukan"}), 404
    paid = rec.get("status") == "dibayar"
    pemasok = rec.get("pemasok") or {}
    lines = ["MOCK KEUANGAN - " + ("BUKTI PEMBAYARAN" if paid else "VOUCHER UTANG"), "",
             f"{kind}: {rec_id}", f"Nomor tagihan: {rec.get('id_tagihan')}",
             f"Pemasok: {pemasok.get('id_pemasok', '-')} - {pemasok.get('nama', '-')}",
             f"Jumlah: Rp{int(float(rec.get(amount_key) or 0)):,}".replace(",", "."),
             f"Status: {rec.get('status')}", "", "Dokumen contoh dari server mock SCM, bukan dokumen resmi."]
    inline = (request.args.get("lihat") or "") in ("1", "true")
    resp = current_app.response_class(_simple_pdf(lines), mimetype="application/pdf")
    resp.headers["Content-Disposition"] = f"{'inline' if inline else 'attachment'}; filename={rec_id}.pdf"
    return resp


@bp.get("/keuangan/v1/royalti/<rid>/pdf")
def fin_royalty_pdf(rid):
    return _mock_finance_pdf("keuangan", rid, "Royalti", "total_royalti")


@bp.get("/keuangan/v1/pembelian-lisensi/<pid>/pdf")
def fin_purchase_pdf(pid):
    return _mock_finance_pdf("keuangan_lisensi", pid, "Pembelian lisensi", "nominal")


@bp.get("/keuangan/v1/royalti")
def fin_list():
    return ok(list(_STORE["keuangan"].values()), total=len(_STORE["keuangan"]))


@bp.post("/keuangan/bayar/<rid>")
@login_or_token_required
def fin_pay(rid):
    body = request.get_json(silent=True) or {}
    status = body.get("status", "dibayar")
    payload = {"status": status, "referensi_pembayaran": f"PAY-{uuid.uuid4().hex[:8].upper()}",
               "catatan": "Simulasi oleh mock Keuangan"}
    try:
        code, resp = _scm("PUT", f"/v1/royalti/{rid}/status", payload, "Keuangan")
    except requests.RequestException as e:
        return err(f"Mock Keuangan gagal menghubungi SCM: {e.__class__.__name__}", 502)
    if code >= 400:
        return err(resp.get("pesan", "SCM menolak pembaruan status"), code, resp)
    if rid in _STORE["keuangan"]:
        _STORE["keuangan"][rid]["status"] = status
    return ok(resp.get("data"), f"Mock Keuangan: status royalti {rid} -> {status}")


@bp.post("/keuangan/v1/pembelian-lisensi")
def fin_license_receive():
    if _FAIL["keuangan"]:
        return _down("keuangan")
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data.get("id_pembelian") or not data.get("nominal"):
        return err("Payload tidak valid: id_pembelian dan nominal wajib", 422)
    inv = f"FIN-LIC-{len(_STORE['keuangan_lisensi']) + 1:04d}"
    _STORE["keuangan_lisensi"][data["id_pembelian"]] = {"id_tagihan": inv, "status": "diterima", **data}
    return ok({"id_tagihan": inv, "status": "diterima", "id_pembelian": data["id_pembelian"]},
              "Tagihan pembelian lisensi diterima Keuangan (mock)", 201)


@bp.get("/keuangan/v1/pembelian-lisensi")
def fin_license_list():
    return ok(list(_STORE["keuangan_lisensi"].values()), total=len(_STORE["keuangan_lisensi"]))


@bp.post("/keuangan/bayar-lisensi/<pid>")
@login_or_token_required
def fin_license_pay(pid):
    body = request.get_json(silent=True) or {}
    status = body.get("status", "dibayar")
    payload = {"status": status, "referensi_pembayaran": f"PAY-{uuid.uuid4().hex[:8].upper()}",
               "catatan": "Simulasi oleh mock Keuangan"}
    try:
        code, resp = _scm("PUT", f"/v1/pembelian-lisensi/{pid}/status", payload, "Keuangan")
    except requests.RequestException as e:
        return err(f"Mock Keuangan gagal menghubungi SCM: {e.__class__.__name__}", 502)
    if code >= 400:
        return err(resp.get("pesan", "SCM menolak pembaruan status"), code, resp)
    if pid in _STORE["keuangan_lisensi"]:
        _STORE["keuangan_lisensi"][pid]["status"] = status
    return ok(resp.get("data"), f"Mock Keuangan: status pembelian lisensi {pid} -> {status}")


@bp.get("/keuangan/v1/gaji")
def fin_payroll():
    if _FAIL["keuangan"]:
        return _down("keuangan")
    emp = (request.args.get("id_pegawai") or "").strip()
    if not emp:
        return err("Parameter id_pegawai wajib", 422)
    if emp not in _employee_ids():
        return err(f"Pegawai {emp} tidak ditemukan", 404)
    data = _mock_payroll(emp)
    return ok(data, total=len(data), id_pegawai=emp)


def _mock_payroll(emp):
    manager = emp == "EMP-012"
    base, allow, cut = (15000000, 3500000, 850000) if manager else (8000000, 1500000, 420000)
    first = date.today().replace(day=1)
    data = []
    for i in range(3):  # 3 periode terakhir (bulan berjalan dikecualikan)
        first = (first - timedelta(days=1)).replace(day=1)
        data.append({"periode": first.strftime("%Y-%m"), "gaji_pokok": base, "tunjangan": allow + i * 50000,
                     "potongan": cut, "total": base + allow + i * 50000 - cut,
                     "status_bayar": "dibayar"})
    return data


@bp.get("/keuangan/v1/gaji/pdf")
def fin_payslip_pdf():
    """Meniru GET /v1/gaji/pdf Keuangan: slip gaji pribadi (periode terbaru jika periode kosong)."""
    if _FAIL["keuangan"]:
        return _down("keuangan")
    emp = (request.args.get("id_pegawai") or "").strip()
    periode = (request.args.get("periode") or "").strip()
    if not emp:
        return jsonify({"error": "parameter id_pegawai wajib diisi"}), 400
    if emp not in _employee_ids():
        return jsonify({"error": f"Pegawai {emp} tidak ditemukan"}), 404
    slips = _mock_payroll(emp)
    slip = next((s for s in slips if s["periode"] == periode), None) if periode else slips[0]
    if not slip:
        return jsonify({"error": f"Slip gaji {emp} periode {periode} tidak ditemukan"}), 404
    emp_row = next(e for e in _EMPLOYEES if e["karyawan_id"] == emp)
    rp = lambda v: f"Rp{int(v):,}".replace(",", ".")
    lines = ["MOCK KEUANGAN - SLIP GAJI", "", f"Nama: {emp_row['nama']} ({emp})",
             f"Divisi: {emp_row['divisi']} - {emp_row['jabatan']}", f"Periode: {slip['periode']}", "",
             f"Gaji pokok: {rp(slip['gaji_pokok'])}", f"Tunjangan: {rp(slip['tunjangan'])}",
             f"Potongan: {rp(slip['potongan'])}", f"Total diterima: {rp(slip['total'])}",
             f"Status: {slip['status_bayar']}", "", "Dokumen contoh dari server mock SCM, bukan dokumen resmi."]
    name = f"slip-gaji-{emp}-{slip['periode']}.pdf"
    inline = (request.args.get("lihat") or "") in ("1", "true")
    resp = current_app.response_class(_simple_pdf(lines), mimetype="application/pdf")
    resp.headers["Content-Disposition"] = f"{'inline' if inline else 'attachment'}; filename={name}"
    return resp
