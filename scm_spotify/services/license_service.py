"""
services/license_service.py — Logika bisnis kontrak lisensi & ketersediaan lagu.

Aturan:
- Status kontrak dihitung dari tanggal hari ini:
    belum berlaku : hari ini < tanggal mulai
    kedaluwarsa   : hari ini > tanggal berakhir
    hampir habis  : sisa hari <= LICENSE_EXPIRING_DAYS
    aktif         : selain itu
- Lagu TERSEDIA di negara X pada tanggal T jika:
    1) pemasok lagu berstatus aktif, dan
    2) ada kontrak milik pemasok tsb (khusus lagu itu atau blanket) yang
       berlaku pada tanggal T dan wilayahnya mencakup X (atau "WW").
- Kontrak khusus lagu diprioritaskan daripada kontrak blanket.
- Setiap kali status dihitung ulang, kontrak 'hampir habis' / 'kedaluwarsa' yang belum
  punya negosiasi aktif/berhasil menghasilkan notifikasi untuk setiap Manager aktif.
"""
import calendar
import re
from datetime import date, datetime

from flask import current_app

COUNTRY_RE = re.compile(r"^[A-Z]{2}$")


def today():
    return date.today()


def parse_date(value, field="tanggal"):
    if not value or not isinstance(value, str):
        raise ValueError(f"{field} wajib diisi dengan format YYYY-MM-DD")
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(f"{field} tidak valid, gunakan format YYYY-MM-DD") from None


def normalize_country(value):
    c = (value or "").strip().upper()
    if not COUNTRY_RE.match(c):
        raise ValueError("Kode negara harus 2 huruf ISO, contoh: ID, MY, SG")
    return c


def parse_territories(value):
    """'id, my ,sg' -> 'ID,MY,SG' (tanpa duplikat). 'WW' = seluruh dunia."""
    if isinstance(value, list):
        parts = value
    else:
        parts = str(value or "").replace(";", ",").split(",")
    out = []
    for p in parts:
        p = str(p).strip().upper()
        if not p:
            continue
        if p != "WW" and not COUNTRY_RE.match(p):
            raise ValueError(f"Kode wilayah '{p}' tidak valid (gunakan kode ISO 2 huruf atau WW)")
        if p not in out:
            out.append(p)
    if not out:
        raise ValueError("Wilayah lisensi wajib diisi, contoh: ID,MY,SG")
    if "WW" in out:
        out = ["WW"]
    return ",".join(out)


def territory_covers(territories, country):
    parts = territories.split(",")
    return "WW" in parts or country in parts


def compute_status(start_date, end_date, on=None, threshold=None):
    on = on or today()
    threshold = current_app.config["LICENSE_EXPIRING_DAYS"] if threshold is None else threshold
    s = parse_date(start_date) if isinstance(start_date, str) else start_date
    e = parse_date(end_date) if isinstance(end_date, str) else end_date
    if on < s:
        return "belum berlaku"
    if on > e:
        return "kedaluwarsa"
    if (e - on).days <= threshold:
        return "hampir habis"
    return "aktif"


def days_left(end_date, on=None):
    on = on or today()
    return (parse_date(end_date) - on).days


def refresh_statuses(db):
    """Sinkronkan kolom status kontrak dengan tanggal hari ini, lalu buat notifikasi kontrak."""
    changed = 0
    for r in db.execute("SELECT id, start_date, end_date, status FROM licenses").fetchall():
        st = compute_status(r["start_date"], r["end_date"])
        if st != r["status"]:
            db.execute("UPDATE licenses SET status=?, updated_at=datetime('now','localtime') WHERE id=?",
                       (st, r["id"]))
            changed += 1
    if changed:
        db.commit()
    sync_contract_notifications(db)
    return changed


# Negosiasi yang masih "menahan" kontrak (kontrak tidak perlu dinotifikasi lagi)
NO_OPEN_NEGOTIATION_SQL = (
    "NOT EXISTS (SELECT 1 FROM negotiations n WHERE n.license_id = l.id "
    "AND n.status NOT IN ('gagal','dibatalkan'))")
CONTRACT_NOTIF_TYPE = {"hampir habis": "kontrak hampir habis", "kedaluwarsa": "kontrak kedaluwarsa"}


def sync_contract_notifications(db):
    """Buat notifikasi untuk tiap Manager aktif atas kontrak hampir habis / kedaluwarsa yang
    belum punya negosiasi (selain gagal/dibatalkan). Index unik mencegah notifikasi ganda."""
    lics = db.execute(
        f"""SELECT l.id, l.status, l.end_date, p.name AS supplier_name FROM licenses l
            JOIN suppliers p ON p.id = l.supplier_id
            WHERE l.status IN ('hampir habis','kedaluwarsa') AND {NO_OPEN_NEGOTIATION_SQL}""").fetchall()
    managers = [r["id"] for r in db.execute("SELECT id FROM users WHERE role='manager' AND active=1")]
    if not lics or not managers:
        return 0
    added = 0
    for l in lics:
        sisa = days_left(l["end_date"])
        if l["status"] == "hampir habis":
            msg = (f"Kontrak {l['id']} ({l['supplier_name']}) berakhir {l['end_date']} "
                   f"({sisa} hari lagi). Buat negosiasi perpanjangan.")
        else:
            msg = (f"Kontrak {l['id']} ({l['supplier_name']}) sudah kedaluwarsa sejak {l['end_date']} "
                   f"({-sisa} hari lalu). Lagu tidak dapat diputar di wilayah kontrak ini.")
        for uid in managers:
            cur = db.execute("INSERT OR IGNORE INTO notifications (user_id, type, ref_id, message) VALUES (?,?,?,?)",
                             (uid, CONTRACT_NOTIF_TYPE[l["status"]], l["id"], msg))
            added += cur.rowcount
    db.commit()
    return added


def enrich_license(row):
    d = dict(row)
    d["sisa_hari"] = days_left(d["end_date"])
    d["wilayah"] = d["territories"].split(",")
    return d


def period_bounds(period):
    """'2026-10' -> (date(2026,10,1), date(2026,10,31))"""
    if not isinstance(period, str) or not re.match(r"^\d{4}-(0[1-9]|1[0-2])$", period.strip()):
        raise ValueError("periode harus berformat YYYY-MM, contoh 2026-10")
    y, m = map(int, period.strip().split("-"))
    return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])


def find_license(db, song, country, start, end=None):
    """
    Cari kontrak yang berlaku untuk lagu+negara pada rentang tanggal [start, end].
    Untuk pengecekan ketersediaan: start = end = tanggal hari ini.
    Untuk royalti: rentang = satu periode bulan (kontrak cukup beririsan).
    """
    end = end or start
    cands = db.execute(
        """SELECT * FROM licenses
           WHERE supplier_id = ? AND (song_id = ? OR song_id IS NULL)
             AND date(start_date) <= date(?) AND date(end_date) >= date(?)
           ORDER BY (song_id IS NULL) ASC, date(start_date) DESC""",
        (song["supplier_id"], song["id"], end.isoformat(), start.isoformat()),
    ).fetchall()
    for c in cands:
        if territory_covers(c["territories"], country):
            return dict(c)
    return None


def check_availability(db, song_id, country, on=None):
    on = on or today()
    country = normalize_country(country)
    song = db.execute(
        """SELECT s.*, p.name AS supplier_name, p.status AS supplier_status
           FROM songs s JOIN suppliers p ON p.id = s.supplier_id WHERE s.id = ?""",
        (song_id,),
    ).fetchone()
    if not song:
        return None
    song = dict(song)
    result = {
        "id_lagu": song["id"], "judul": song["title"], "artis": song["artist"],
        "id_pemasok": song["supplier_id"], "nama_pemasok": song["supplier_name"],
        "negara": country, "tanggal_cek": on.isoformat(),
        "tersedia": False, "alasan": "", "kontrak": None,
    }
    if song["supplier_status"] != "aktif":
        result["alasan"] = "Pemasok berstatus nonaktif"
        return result
    lic = find_license(db, song, country, on)
    if lic:
        result["tersedia"] = True
        result["alasan"] = "Kontrak lisensi berlaku untuk wilayah ini"
        result["kontrak"] = {
            "id_kontrak": lic["id"], "tanggal_mulai": lic["start_date"],
            "tanggal_berakhir": lic["end_date"], "wilayah": lic["territories"].split(","),
            "status": compute_status(lic["start_date"], lic["end_date"], on),
        }
        return result
    # Jelaskan alasan tidak tersedia
    any_lic = db.execute(
        "SELECT * FROM licenses WHERE supplier_id=? AND (song_id=? OR song_id IS NULL)",
        (song["supplier_id"], song["id"]),
    ).fetchall()
    if not any_lic:
        result["alasan"] = "Belum ada kontrak lisensi untuk lagu/pemasok ini"
    elif not any(territory_covers(l["territories"], country) for l in any_lic):
        result["alasan"] = f"Wilayah kontrak tidak mencakup negara {country}"
    else:
        result["alasan"] = f"Kontrak untuk wilayah {country} sudah kedaluwarsa atau belum berlaku"
    return result


def validate_license_payload(db, data, existing=None):
    """Validasi input kontrak. Mengembalikan dict bersih atau raise ValueError."""
    merged = dict(existing or {})
    merged.update({k: v for k, v in data.items() if v is not None})

    supplier_id = str(merged.get("supplier_id") or "").strip()
    if not supplier_id:
        raise ValueError("Pemasok wajib dipilih")
    if not db.execute("SELECT 1 FROM suppliers WHERE id=?", (supplier_id,)).fetchone():
        raise ValueError(f"Pemasok {supplier_id} tidak ditemukan")

    song_id = merged.get("song_id")
    song_id = str(song_id).strip() if song_id not in (None, "") else None
    if song_id:
        s = db.execute("SELECT supplier_id FROM songs WHERE id=?", (song_id,)).fetchone()
        if not s:
            raise ValueError(f"Lagu {song_id} tidak ditemukan")
        if s["supplier_id"] != supplier_id:
            raise ValueError("Lagu yang dipilih bukan milik pemasok kontrak ini")

    start = parse_date(merged.get("start_date"), "Tanggal mulai")
    end = parse_date(merged.get("end_date"), "Tanggal berakhir")
    if end <= start:
        raise ValueError("Tanggal berakhir harus setelah tanggal mulai")

    territories = parse_territories(merged.get("territories"))

    try:
        rate = float(merged.get("royalty_rate"))
    except (TypeError, ValueError):
        raise ValueError("Tarif royalti harus berupa angka") from None
    if rate <= 0:
        raise ValueError("Tarif royalti harus lebih dari 0")
    if rate > 100000:
        raise ValueError("Tarif royalti per pemutaran tidak wajar (maksimal Rp100.000)")

    # Cegah duplikat: pemasok + cakupan lagu sama, tanggal beririsan, wilayah beririsan
    q = """SELECT id, territories FROM licenses
           WHERE supplier_id=? AND ((song_id IS NULL AND ? IS NULL) OR song_id=?)
             AND date(start_date) <= date(?) AND date(end_date) >= date(?)"""
    params = [supplier_id, song_id, song_id, end.isoformat(), start.isoformat()]
    if existing:
        q += " AND id <> ?"
        params.append(existing["id"])
    new_terr = set(territories.split(","))
    for r in db.execute(q, params).fetchall():
        old_terr = set(r["territories"].split(","))
        if "WW" in old_terr or "WW" in new_terr or old_terr & new_terr:
            raise LookupError(
                f"Kontrak duplikat: {r['id']} sudah mencakup pemasok, wilayah, dan periode yang sama")

    return {
        "supplier_id": supplier_id, "song_id": song_id,
        "start_date": start.isoformat(), "end_date": end.isoformat(),
        "territories": territories, "royalty_rate": round(rate, 2),
        "status": compute_status(start, end),
        "notes": (str(merged.get("notes")).strip() if merged.get("notes") else None),
    }
