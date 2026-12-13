"""
services/negotiation_service.py — Logika bisnis negosiasi kontrak lisensi.

Alur status:
  ditugaskan --(pegawai: mulai)--> berlangsung --(pegawai: kirim hasil sepakat)--> menunggu persetujuan
                                         |                                              |
                                         +--(pegawai: kirim hasil gagal)--> gagal       +--(manager: setujui)--> berhasil
                                                                                        +--(manager: tolak)----> berlangsung
  ditugaskan / berlangsung --(manager: batalkan)--> dibatalkan

Saat disetujui: kontrak baru dibuat di tabel licenses (kontrak lama TIDAK diubah) dan,
jika license_fee > 0, tagihan pembelian lisensi dibuat berstatus 'belum diajukan'.

Integrasi HRM (tugas), sesuai kesepakatan dengan HRM (Kelompok 10):
- Jika HRM_TASK_PATH diisi, HRM yang memilih pengerja. Saat negosiasi dibuat, SCM mengirim POST /v1/tugas
  (ref = NEG-xxxx) dan menugaskan negosiasi ke akun SCM milik karyawan pilihan HRM. HRM tidak pernah memilih
  manager atau pegawai yang cuti. HRM tidak dapat dihubungi -> negosiasi tidak dibuat (502).
- Status tugas di HRM dimajukan oleh SCM (HRM_TASK_STATUS_PATH): mulai -> dikerjakan; berhasil / gagal /
  dibatalkan -> selesai + hasil. Kegagalan langkah ini tidak menggagalkan alur negosiasi (dicoba ulang,
  error disimpan di hrm_task_error).
- Jika HRM_TASK_PATH kosong, Manager SCM memilih pegawai sendiri (cek cuti lewat GET /v1/karyawan).
"""
from datetime import timedelta

from database.db import next_id
from services import license_service as ls
from services.integration_service import (create_hrm_task, fetch_employees, hrm_task_enabled, log_activity,
                                          update_hrm_task_status)
from services.purchase_service import get_purchase

TYPES = ("perpanjangan", "pembelian baru")
ACTIVE = ("ditugaskan", "berlangsung", "menunggu persetujuan")


class NegotiationError(Exception):
    """Error dengan kode HTTP (422 validasi, 403 akses, 404, 409 urutan/konflik, 502 sistem lain)."""

    def __init__(self, message, code=422, detail=None):
        super().__init__(message)
        self.code = code
        self.detail = detail


NEG_SELECT = """
SELECT n.*, p.name AS supplier_name, s.title AS song_title,
       ub.full_name AS assigned_by_name, ut.full_name AS assigned_to_name,
       ut.hrm_employee_id AS assigned_to_employee_id,
       l.end_date AS license_end_date, l.status AS license_status,
       (SELECT b.id FROM license_purchases b WHERE b.negotiation_id = n.id) AS purchase_id,
       (SELECT b.payment_status FROM license_purchases b WHERE b.negotiation_id = n.id) AS purchase_status
FROM negotiations n
JOIN suppliers p ON p.id = n.supplier_id
LEFT JOIN songs s ON s.id = n.song_id
JOIN users ub ON ub.id = n.assigned_by
JOIN users ut ON ut.id = n.assigned_to
LEFT JOIN licenses l ON l.id = n.license_id
"""


# ----------------------------------------------------------------- notifikasi
def notify(db, user_id, ntype, ref_id, message, replace=True):
    """Tambah notifikasi (tanpa commit). replace=True: notifikasi lama dengan kunci sama diganti
    yang baru (belum dibaca), sehingga index unik tidak menahan pemberitahuan berikutnya."""
    if not user_id:
        return
    verb = "INSERT OR REPLACE" if replace else "INSERT OR IGNORE"
    db.execute(f"{verb} INTO notifications (user_id, type, ref_id, message) VALUES (?,?,?,?)",
               (user_id, ntype, ref_id, message[:400]))


def clear_contract_notifications(db, license_id):
    if license_id:
        db.execute("DELETE FROM notifications WHERE ref_id=? AND type IN ('kontrak hampir habis','kontrak kedaluwarsa')",
                   (license_id,))


# ----------------------------------------------------------------- baca
def get_negotiation(db, nid):
    r = db.execute(NEG_SELECT + " WHERE n.id=?", (nid,)).fetchone()
    return dict(r) if r else None


def list_negotiations(db, user, status=None, ntype=None, assigned_to=None):
    sql, params = NEG_SELECT + " WHERE 1=1", []
    if user["role"] != "manager":
        sql += " AND n.assigned_to=?"
        params.append(user["id"])
    elif assigned_to:
        sql += " AND (n.assigned_to=? OR ut.hrm_employee_id=?)"
        params += [assigned_to, assigned_to]
    if status:
        sql += " AND n.status=?"
        params.append(status)
    if ntype:
        sql += " AND n.type=?"
        params.append(ntype)
    sql += """ ORDER BY CASE n.status WHEN 'menunggu persetujuan' THEN 0 WHEN 'ditugaskan' THEN 1
                 WHEN 'berlangsung' THEN 2 ELSE 3 END, n.created_at DESC, n.id DESC"""
    return [dict(r) for r in db.execute(sql, params)]


def detail(db, neg):
    out = dict(neg)
    lic_sql = """SELECT l.*, p.name AS supplier_name, s.title AS song_title FROM licenses l
                 JOIN suppliers p ON p.id=l.supplier_id LEFT JOIN songs s ON s.id=l.song_id WHERE l.id=?"""
    old = db.execute(lic_sql, (neg["license_id"],)).fetchone() if neg["license_id"] else None
    new = db.execute(lic_sql, (neg["result_license_id"],)).fetchone() if neg["result_license_id"] else None
    out["kontrak_lama"] = ls.enrich_license(old) if old else None
    out["kontrak_hasil"] = ls.enrich_license(new) if new else None
    out["pembelian_lisensi"] = get_purchase(db, neg["purchase_id"]) if neg.get("purchase_id") else None
    out["tugas_hrm"] = hrm_task_info(neg)
    return out


# ----------------------------------------------------------------- tugas di HRM
def hrm_task_info(neg):
    """Ringkasan tugas HRM yang tersimpan (tanpa memanggil HRM)."""
    emp = neg.get("hrm_task_employee_id")
    return {"aktif": hrm_task_enabled(), "tugas_id": neg.get("hrm_task_id"), "karyawan_id": emp,
            "cocok": (emp == neg.get("assigned_to_employee_id")) if emp else None, "error": neg.get("hrm_task_error")}


def _task_title(neg):
    target = f"kontrak {neg['license_id']}" if neg["license_id"] else "lisensi baru"
    return f"Negosiasi {neg['type']} {target} ({neg['supplier_name']})"


def ensure_hrm_task(db, nid):
    """Catat tugas negosiasi di HRM jika belum tercatat. Tidak pernah melempar error ke alur negosiasi."""
    neg = get_negotiation(db, nid)
    if not neg or neg["hrm_task_id"] or not hrm_task_enabled():
        return neg
    try:
        ok, data, error = create_hrm_task(db, nid, _task_title(neg), neg["due_date"])
    except Exception as e:  # pragma: no cover - jaga-jaga, alur negosiasi tidak boleh gagal karena HRM
        ok, data, error = False, None, f"{e.__class__.__name__}: {e}"
    if ok:
        db.execute("UPDATE negotiations SET hrm_task_id=?, hrm_task_employee_id=?, hrm_task_error=NULL WHERE id=?",
                   (data["tugas_id"], data["karyawan_id"], nid))
        db.commit()
        same = data["karyawan_id"] == neg["assigned_to_employee_id"]
        log_activity(db, "negosiasi", f"Tugas {nid} dicatat di HRM sebagai {data['tugas_id']}"
                     + ("" if same else f" (HRM memilih {data['karyawan_id'] or '-'}, "
                                        f"SCM menugaskan {neg['assigned_to_employee_id'] or '-'})"))
    else:
        db.execute("UPDATE negotiations SET hrm_task_error=? WHERE id=?", ((error or "")[:300], nid))
        db.commit()
    return get_negotiation(db, nid)


def _push_hrm_status(db, nid, status, hasil=None, catatan=None):
    """Pastikan tugas tercatat di HRM, lalu majukan statusnya (jika HRM_TASK_STATUS_PATH diisi)."""
    neg = ensure_hrm_task(db, nid)
    if not neg or not neg["hrm_task_id"]:
        return
    try:
        ok, error = update_hrm_task_status(db, neg["hrm_task_id"], status, hasil, catatan)
    except Exception as e:  # pragma: no cover
        ok, error = False, f"{e.__class__.__name__}: {e}"
    if ok is None:
        return
    db.execute("UPDATE negotiations SET hrm_task_error=? WHERE id=?", (None if ok else (error or "")[:300], nid))
    db.commit()


def _hrm_status_for(neg):
    """Status tugas HRM yang sesuai dengan status negosiasi SCM saat ini: (status, hasil, catatan) atau None."""
    s = neg["status"]
    if s in ("berlangsung", "menunggu persetujuan"):
        return "dikerjakan", None, None
    if s == "berhasil":
        return "selesai", "berhasil", f"Kontrak baru {neg['result_license_id']}"
    if s == "gagal":
        return "selesai", "gagal", neg["result_notes"]
    if s == "dibatalkan":
        return "selesai", "dibatalkan", neg["result_notes"]
    return None  # ditugaskan: cukup tercatat (status 'baru' di HRM)


def resync_hrm_task(db, nid):
    """Kirim ulang tugas & statusnya ke HRM (dipakai Manager jika sinkron sebelumnya gagal)."""
    neg = _require(get_negotiation(db, nid), nid)
    if not hrm_task_enabled():
        raise NegotiationError("Integrasi tugas HRM tidak diaktifkan (HRM_TASK_PATH kosong)", 409)
    target = _hrm_status_for(neg)
    if target:
        _push_hrm_status(db, nid, *target)
    else:
        ensure_hrm_task(db, nid)
    neg = get_negotiation(db, nid)
    if not neg["hrm_task_id"] or neg["hrm_task_error"]:
        raise NegotiationError(f"Sinkron ke HRM masih gagal: {neg['hrm_task_error'] or 'tugas belum tercatat'}", 502)
    log_activity(db, "negosiasi", f"Tugas {nid} disinkronkan ulang ke HRM ({neg['hrm_task_id']}"
                 + (f", status {target[0]}" if target else "") + ")")
    return neg


def can_view(user, neg):
    return user["role"] == "manager" or neg["assigned_to"] == user["id"]


def _require(neg, nid):
    if not neg:
        raise NegotiationError(f"Negosiasi {nid} tidak ditemukan", 404)
    return neg


def _require_status(neg, allowed, action):
    if neg["status"] not in allowed:
        raise NegotiationError(
            f"Negosiasi {neg['id']} berstatus '{neg['status']}', tidak dapat {action} "
            f"(harus berstatus: {', '.join(allowed)})", 409)


def _require_owner(user, neg):
    if neg["assigned_to"] != user["id"]:
        raise NegotiationError("Akses ditolak: hanya pegawai yang ditugaskan yang dapat mengerjakan negosiasi ini", 403)


# ----------------------------------------------------------------- buat
def _resolve_staff(db, value):
    v = str(value or "").strip()
    if not v:
        raise NegotiationError("assigned_to (pegawai yang ditugaskan) wajib diisi", 422)
    u = db.execute("SELECT * FROM users WHERE id=? OR hrm_employee_id=?", (v, v)).fetchone()
    if not u or u["role"] != "pegawai" or not u["active"]:
        raise NegotiationError(f"'{v}' bukan pegawai aktif yang memiliki akun SCM", 422)
    return dict(u)


def _check_not_on_leave(db, staff):
    """Cek status pegawai di HRM. HRM tidak bisa dihubungi -> 502; pegawai cuti -> 409."""
    ok, employees, error = fetch_employees(db)
    if not ok:
        raise NegotiationError(
            f"Status cuti pegawai tidak dapat diperiksa karena HRM tidak dapat dihubungi ({error}). "
            "Negosiasi belum dibuat, silakan coba lagi.", 502)
    emp = next((e for e in employees if e["id_pegawai"] == staff["hrm_employee_id"]), None)
    if emp and emp["status"] == "cuti":
        raise NegotiationError(
            f"{staff['full_name']} ({staff['hrm_employee_id']}) sedang cuti menurut HRM, pilih pegawai lain", 409)


def create(db, user, body):
    ntype = str(body.get("type") or body.get("jenis") or "").strip().lower()
    if ntype not in TYPES:
        raise NegotiationError("type wajib 'perpanjangan' atau 'pembelian baru'", 422)

    license_id = str(body.get("license_id") or "").strip() or None
    lic = None
    if license_id:
        lic = db.execute("SELECT * FROM licenses WHERE id=?", (license_id,)).fetchone()
        if not lic:
            raise NegotiationError(f"Kontrak {license_id} tidak ditemukan", 404)
    if ntype == "perpanjangan":
        if not lic:
            raise NegotiationError("license_id wajib diisi untuk negosiasi perpanjangan", 422)
        supplier_id, song_id = lic["supplier_id"], lic["song_id"]
    elif lic:
        supplier_id, song_id = lic["supplier_id"], lic["song_id"]
    else:
        supplier_id = str(body.get("supplier_id") or "").strip()
        song_id = str(body.get("song_id") or "").strip() or None
        if not supplier_id:
            raise NegotiationError("supplier_id wajib diisi untuk pembelian baru", 422)
        if not db.execute("SELECT 1 FROM suppliers WHERE id=?", (supplier_id,)).fetchone():
            raise NegotiationError(f"Pemasok {supplier_id} tidak ditemukan", 422)
        if song_id:
            s = db.execute("SELECT supplier_id FROM songs WHERE id=?", (song_id,)).fetchone()
            if not s:
                raise NegotiationError(f"Lagu {song_id} tidak ditemukan", 422)
            if s["supplier_id"] != supplier_id:
                raise NegotiationError("Lagu yang dipilih bukan milik pemasok tersebut", 422)

    try:
        due = ls.parse_date(body.get("due_date"), "Tenggat (due_date)")
    except ValueError as e:
        raise NegotiationError(str(e), 422) from None
    if due < ls.today():
        raise NegotiationError("Tenggat tidak boleh sebelum hari ini", 422)

    if license_id:
        active = db.execute(
            f"SELECT id, status FROM negotiations WHERE license_id=? AND status IN ({','.join('?' * len(ACTIVE))})",
            (license_id, *ACTIVE)).fetchone()
        if active:
            raise NegotiationError(
                f"Kontrak {license_id} sudah memiliki negosiasi aktif {active['id']} ({active['status']})", 409)

    nid = next_id(db, "negotiations", "NEG-", 4)
    sup_name = db.execute("SELECT name FROM suppliers WHERE id=?", (supplier_id,)).fetchone()["name"]
    target = f"kontrak {license_id}" if license_id else f"lisensi baru {sup_name}" + (f" ({song_id})" if song_id else "")
    task = None
    if hrm_task_enabled():
        title = f"Negosiasi {ntype} {'kontrak ' + license_id if license_id else 'lisensi baru'} ({sup_name})"
        staff, task = _assign_via_hrm(db, nid, title, due.isoformat())
    else:
        staff = _resolve_staff(db, body.get("assigned_to"))
        _check_not_on_leave(db, staff)

    db.execute("""INSERT INTO negotiations (id, type, license_id, supplier_id, song_id, assigned_by, assigned_to, due_date,
                                           hrm_task_id, hrm_task_employee_id)
                  VALUES (?,?,?,?,?,?,?,?,?,?)""",
               (nid, ntype, license_id, supplier_id, song_id, user["id"], staff["id"], due.isoformat(),
                task and task["tugas_id"], task and task["karyawan_id"]))
    notify(db, staff["id"], "tugas negosiasi", nid,
           f"Anda ditugaskan negosiasi {ntype} {target} oleh {user['full_name']}, tenggat {due.isoformat()}.")
    clear_contract_notifications(db, license_id)
    db.commit()
    log_activity(db, "negosiasi", f"Negosiasi {nid} ({ntype} {target}) ditugaskan ke {staff['full_name']}"
                 + (f" (dipilih HRM, tugas {task['tugas_id']})" if task else ""))
    return get_negotiation(db, nid)


def _assign_via_hrm(db, nid, title, due):
    """Minta HRM memilih pengerja (POST /v1/tugas), lalu cari akun pegawai SCM-nya. Return (staff, task)."""
    ref = nid
    for attempt in range(2, 7):
        ok, task, error = create_hrm_task(db, ref, title, due)
        if not ok:
            raise NegotiationError(f"HRM tidak dapat menugaskan pegawai ({error}). Negosiasi belum dibuat, "
                                   "silakan coba lagi.", 502)
        if task["karyawan_id"]:
            break
        # 409 tanpa karyawan_id: ref ini sudah dipakai tugas lama di HRM (mis. setelah reset demo SCM saja)
        ref = f"{nid}-{attempt}"
    else:
        raise NegotiationError(f"Nomor {nid} sudah dipakai tugas lama di HRM. Reset data demo HRM juga, lalu coba lagi.", 409)
    row = db.execute("SELECT * FROM users WHERE hrm_employee_id=?", (task["karyawan_id"],)).fetchone()
    if not row or row["role"] != "pegawai" or not row["active"]:
        reason = f"Karyawan {task['karyawan_id']} pilihan HRM belum punya akun pegawai SCM yang aktif"
        update_hrm_task_status(db, task["tugas_id"], "selesai", "dibatalkan", reason)  # jangan biarkan tugas menggantung
        raise NegotiationError(f"{reason}. Tugas {task['tugas_id']} di HRM dibatalkan; hubungkan akun lewat "
                               "DEMO_HRM_IDS atau hubungi HRM.", 409)
    return dict(row), task


# ----------------------------------------------------------------- alur pegawai
def start(db, user, nid):
    neg = _require(get_negotiation(db, nid), nid)
    _require_owner(user, neg)
    _require_status(neg, ("ditugaskan",), "dimulai")
    db.execute("""UPDATE negotiations SET status='berlangsung', started_at=datetime('now','localtime'),
                  updated_at=datetime('now','localtime') WHERE id=?""", (nid,))
    db.commit()
    log_activity(db, "negosiasi", f"{user['full_name']} memulai negosiasi {nid}")
    _push_hrm_status(db, nid, "dikerjakan")
    return get_negotiation(db, nid)


def _proposal(db, neg, body):
    """Validasi usulan hasil 'sepakat'. Untuk perpanjangan, nilai kosong diisi dari kontrak lama."""
    old = None
    if neg["license_id"]:
        old = dict(db.execute("SELECT * FROM licenses WHERE id=?", (neg["license_id"],)).fetchone())
    start_raw = body.get("proposed_start_date")
    if not start_raw and old and neg["type"] == "perpanjangan":
        start_raw = (ls.parse_date(old["end_date"]) + timedelta(days=1)).isoformat()
    terr_raw = body.get("proposed_territories")
    if not terr_raw and old:
        terr_raw = old["territories"]
    rate_raw = body.get("proposed_rate")
    if rate_raw in (None, "") and old:
        rate_raw = old["royalty_rate"]
    try:
        fee = float(body.get("license_fee") if body.get("license_fee") not in (None, "") else 0)
    except (TypeError, ValueError):
        raise ValueError("license_fee harus berupa angka") from None
    if fee < 0:
        raise ValueError("license_fee tidak boleh negatif")
    payload = {"supplier_id": neg["supplier_id"], "song_id": neg["song_id"], "start_date": start_raw,
               "end_date": body.get("proposed_end_date"), "territories": terr_raw, "royalty_rate": rate_raw}
    # pakai validasi kontrak yang sudah ada (tanggal, tarif, wilayah, tumpang tindih)
    clean = ls.validate_license_payload(db, payload)
    return clean, round(fee, 2)


def submit_result(db, user, nid, body):
    neg = _require(get_negotiation(db, nid), nid)
    _require_owner(user, neg)
    _require_status(neg, ("berlangsung",), "dikirim hasilnya")
    hasil = str(body.get("hasil") or "").strip().lower()
    notes = str(body.get("result_notes") or "").strip()[:1000] or None
    if hasil == "sepakat":
        try:
            clean, fee = _proposal(db, neg, body)
        except LookupError as e:
            raise NegotiationError(str(e), 409) from None
        except ValueError as e:
            raise NegotiationError(str(e), 422) from None
        db.execute("""UPDATE negotiations SET status='menunggu persetujuan', proposed_start_date=?, proposed_end_date=?,
                      proposed_territories=?, proposed_rate=?, license_fee=?, result_notes=?,
                      submitted_at=datetime('now','localtime'), updated_at=datetime('now','localtime') WHERE id=?""",
                   (clean["start_date"], clean["end_date"], clean["territories"], clean["royalty_rate"], fee, notes, nid))
        msg = (f"{user['full_name']} mengirim hasil SEPAKAT negosiasi {nid}: {clean['start_date']} s/d "
               f"{clean['end_date']}, wilayah {clean['territories']}, tarif Rp{clean['royalty_rate']:g}, "
               f"biaya lisensi Rp{fee:,.0f}. Menunggu persetujuan Anda.".replace(",", "."))
    elif hasil == "gagal":
        if not notes:
            raise NegotiationError("result_notes (alasan kegagalan) wajib diisi untuk hasil gagal", 422)
        db.execute("""UPDATE negotiations SET status='gagal', result_notes=?, submitted_at=datetime('now','localtime'),
                      decided_at=datetime('now','localtime'), updated_at=datetime('now','localtime') WHERE id=?""",
                   (notes, nid))
        msg = f"{user['full_name']} melaporkan negosiasi {nid} GAGAL: {notes}"
    else:
        raise NegotiationError("Field 'hasil' wajib 'sepakat' atau 'gagal'", 422)
    notify(db, neg["assigned_by"], "hasil negosiasi", nid, msg)
    db.commit()
    log_activity(db, "negosiasi", f"Hasil negosiasi {nid} dikirim: {hasil}")
    if hasil == "gagal":
        ls.sync_contract_notifications(db)  # kontrak kembali perlu ditindaklanjuti Manager
        _push_hrm_status(db, nid, "selesai", "gagal", notes)
    return get_negotiation(db, nid)


# ----------------------------------------------------------------- keputusan manager
def approve(db, user, nid):
    neg = _require(get_negotiation(db, nid), nid)
    _require_status(neg, ("menunggu persetujuan",), "disetujui")
    payload = {"supplier_id": neg["supplier_id"], "song_id": neg["song_id"],
               "start_date": neg["proposed_start_date"], "end_date": neg["proposed_end_date"],
               "territories": neg["proposed_territories"], "royalty_rate": neg["proposed_rate"]}
    if neg["type"] == "perpanjangan":
        if not payload["start_date"]:
            old_end = db.execute("SELECT end_date FROM licenses WHERE id=?", (neg["license_id"],)).fetchone()["end_date"]
            payload["start_date"] = (ls.parse_date(old_end) + timedelta(days=1)).isoformat()
        payload["notes"] = f"Perpanjangan {neg['license_id']} ({nid})"
    else:
        payload["notes"] = f"Pembelian lisensi baru ({nid})"
    try:
        clean = ls.validate_license_payload(db, payload)
    except LookupError as e:
        raise NegotiationError(str(e), 409) from None
    except ValueError as e:
        raise NegotiationError(f"Usulan kontrak tidak valid: {e}", 422) from None

    purchase_id = None
    try:  # satu transaksi: kontrak baru + status negosiasi + tagihan + notifikasi
        lid = next_id(db, "licenses", "LIC-", 3)
        db.execute(f"INSERT INTO licenses (id,{','.join(clean)}) VALUES (?{',?' * len(clean)})", [lid, *clean.values()])
        db.execute("""UPDATE negotiations SET status='berhasil', result_license_id=?, decided_at=datetime('now','localtime'),
                      updated_at=datetime('now','localtime') WHERE id=?""", (lid, nid))
        if (neg["license_fee"] or 0) > 0:
            purchase_id = next_id(db, "license_purchases", "BLI-", 4)
            db.execute("""INSERT INTO license_purchases (id, negotiation_id, license_id, supplier_id, amount, notes)
                          VALUES (?,?,?,?,?,?)""",
                       (purchase_id, nid, lid, neg["supplier_id"], neg["license_fee"],
                        f"Biaya lisensi hasil negosiasi {nid}"))
        notify(db, neg["assigned_to"], "hasil negosiasi", nid,
               f"Hasil negosiasi {nid} DISETUJUI oleh {user['full_name']}. Kontrak baru {lid} dibuat"
               + (f", tagihan {purchase_id} disiapkan." if purchase_id else "."))
        clear_contract_notifications(db, neg["license_id"])
        db.commit()
    except Exception:
        db.rollback()
        raise
    log_activity(db, "negosiasi", f"Negosiasi {nid} disetujui: kontrak baru {lid}"
                 + (f", pembelian lisensi {purchase_id} Rp{neg['license_fee']:,.0f}".replace(",", ".") if purchase_id else ""))
    _push_hrm_status(db, nid, "selesai", "berhasil", f"Kontrak baru {lid}")
    return get_negotiation(db, nid)


def reject(db, user, nid, reason):
    neg = _require(get_negotiation(db, nid), nid)
    _require_status(neg, ("menunggu persetujuan",), "ditolak")
    reason = str(reason or "").strip()[:1000]
    if not reason:
        raise NegotiationError("Alasan penolakan wajib diisi (field 'alasan')", 422)
    db.execute("""UPDATE negotiations SET status='berlangsung', result_notes=?, updated_at=datetime('now','localtime')
                  WHERE id=?""", (f"Ditolak Manager: {reason}", nid))
    notify(db, neg["assigned_to"], "hasil negosiasi", nid,
           f"Hasil negosiasi {nid} DITOLAK oleh {user['full_name']}: {reason}. Silakan lanjutkan negosiasi.")
    db.commit()
    log_activity(db, "negosiasi", f"Hasil negosiasi {nid} ditolak Manager, kembali berlangsung")
    return get_negotiation(db, nid)


def cancel(db, user, nid, reason=None):
    neg = _require(get_negotiation(db, nid), nid)
    _require_status(neg, ("ditugaskan", "berlangsung"), "dibatalkan")
    reason = str(reason or "").strip()[:1000] or None
    db.execute("""UPDATE negotiations SET status='dibatalkan', result_notes=COALESCE(?, result_notes),
                  decided_at=datetime('now','localtime'), updated_at=datetime('now','localtime') WHERE id=?""",
               (f"Dibatalkan Manager: {reason}" if reason else None, nid))
    notify(db, neg["assigned_to"], "info", nid,
           f"Negosiasi {nid} dibatalkan oleh {user['full_name']}" + (f": {reason}" if reason else "."))
    db.commit()
    log_activity(db, "negosiasi", f"Negosiasi {nid} dibatalkan")
    ls.sync_contract_notifications(db)
    _push_hrm_status(db, nid, "selesai", "dibatalkan", reason)
    return get_negotiation(db, nid)
