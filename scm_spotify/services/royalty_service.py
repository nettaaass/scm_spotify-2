"""
services/royalty_service.py — Penerimaan rekap pemutaran & perhitungan royalti.

Rumus: Royalti = Jumlah Pemutaran x Tarif Royalti per Pemutaran
Tarif diambil dari kontrak lisensi yang berlaku untuk lagu + pemasok + negara
pada periode pemutaran (kontrak khusus lagu diprioritaskan).
"""
from database.db import next_id
from services import license_service as ls
from services.money import rupiah

PAYMENT_STATUSES = ("belum diajukan", "gagal kirim", "diajukan", "diproses", "dibayar", "ditolak")


def calculate(play_count, rate):
    return round(int(play_count) * float(rate), 2)


def _item_value(item, *keys):
    for k in keys:
        if k in item and item[k] not in (None, ""):
            return item[k]
    return None


def process_recap(db, payload, source="CRM"):
    """
    Terima rekap pemutaran. Format yang diterima:
      {"periode": "2026-10", "items": [{"id_lagu": "TRK-0001", "negara": "ID", "jumlah_pemutaran": 10000}]}
    atau satu item langsung:
      {"periode": "2026-10", "id_lagu": "TRK-0001", "negara": "ID", "jumlah_pemutaran": 10000}
    Mengembalikan (diterima[], ditolak[]).
    """
    if not isinstance(payload, dict):
        raise ValueError("Body harus berupa objek JSON")
    period = _item_value(payload, "periode", "period")
    if not period:
        raise ValueError("Field 'periode' wajib diisi (format YYYY-MM)")
    p_start, p_end = ls.period_bounds(str(period))
    period = p_start.strftime("%Y-%m")

    items = payload.get("items")
    if items is None:
        items = [payload]
    if not isinstance(items, list) or not items:
        raise ValueError("Field 'items' harus berupa list dan tidak boleh kosong")
    if len(items) > 1000:
        raise ValueError("Maksimal 1000 item per rekap")

    batch_ref = _item_value(payload, "id_rekap", "batch_ref", "referensi")
    accepted, rejected = [], []

    for idx, item in enumerate(items):
        ref = {"index": idx}
        try:
            if not isinstance(item, dict):
                raise ValueError("Item harus berupa objek JSON")
            song_id = _item_value(item, "id_lagu", "song_id", "id_konten")
            ref["id_lagu"] = song_id
            if not song_id:
                raise ValueError("id_lagu wajib diisi")
            country = ls.normalize_country(_item_value(item, "negara", "country") or "")
            ref["negara"] = country
            raw = _item_value(item, "jumlah_pemutaran", "play_count", "jumlah")
            try:
                if raw is None or isinstance(raw, bool):
                    raise ValueError
                if isinstance(raw, float):
                    if not raw.is_integer():
                        raise ValueError
                    plays = int(raw)
                else:
                    plays = int(str(raw).strip())
            except (TypeError, ValueError):
                raise ValueError("jumlah_pemutaran harus bilangan bulat") from None
            if plays <= 0:
                raise ValueError("jumlah_pemutaran harus lebih dari 0")

            song = db.execute("SELECT * FROM songs WHERE id=?", (str(song_id),)).fetchone()
            if not song:
                raise LookupError(f"Lagu {song_id} tidak ditemukan di katalog SCM")
            song = dict(song)

            dup = db.execute(
                "SELECT r.id FROM playback_records p LEFT JOIN royalties r ON r.playback_id=p.id "
                "WHERE p.period=? AND p.song_id=? AND p.country=?",
                (period, song["id"], country),
            ).fetchone()
            if dup:
                raise FileExistsError(
                    f"Rekap periode {period} untuk {song['id']} di {country} sudah pernah diterima "
                    f"({dup['id'] or 'tanpa royalti'})")

            lic = ls.find_license(db, song, country, p_start, p_end)
            if not lic:
                raise PermissionError(
                    f"Tidak ada kontrak lisensi yang berlaku untuk {song['id']} di {country} pada periode {period}")

            cur = db.execute(
                "INSERT INTO playback_records (period, song_id, country, play_count, source, batch_ref) "
                "VALUES (?,?,?,?,?,?)",
                (period, song["id"], country, plays, source, batch_ref),
            )
            amount = calculate(plays, lic["royalty_rate"])
            rid = next_id(db, "royalties", "ROY-", 4)
            db.execute(
                """INSERT INTO royalties (id, playback_id, period, song_id, supplier_id, license_id,
                       country, play_count, rate, amount) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (rid, cur.lastrowid, period, song["id"], song["supplier_id"], lic["id"],
                 country, plays, lic["royalty_rate"], amount),
            )
            accepted.append({
                "id_royalti": rid, "id_lagu": song["id"], "negara": country, "periode": period,
                "jumlah_pemutaran": plays, "id_kontrak": lic["id"],
                "tarif_per_pemutaran": rupiah(lic["royalty_rate"]), "total_royalti": rupiah(amount),
            })
        except (ValueError, LookupError, FileExistsError, PermissionError) as e:
            code = {LookupError: "TIDAK_DITEMUKAN", FileExistsError: "DUPLIKAT",
                    PermissionError: "TIDAK_ADA_LISENSI"}.get(type(e), "VALIDASI")
            rejected.append({**ref, "kode": code, "alasan": str(e)})

    db.commit()
    return period, accepted, rejected


ROYALTY_SELECT = """
SELECT r.*, s.title AS song_title, s.artist AS song_artist, p.name AS supplier_name
FROM royalties r
JOIN songs s ON s.id = r.song_id
JOIN suppliers p ON p.id = r.supplier_id
"""


def get_royalty(db, rid):
    r = db.execute(ROYALTY_SELECT + " WHERE r.id = ?", (rid,)).fetchone()
    return dict(r) if r else None


def summary(db):
    out = {s: {"jumlah": 0, "total": 0} for s in PAYMENT_STATUSES}
    for r in db.execute(
            "SELECT payment_status, COUNT(*) c, COALESCE(SUM(amount),0) t FROM royalties GROUP BY payment_status"):
        out[r["payment_status"]] = {"jumlah": r["c"], "total": r["t"]}
    total = db.execute("SELECT COUNT(*) c, COALESCE(SUM(amount),0) t FROM royalties").fetchone()
    return {"per_status": out, "jumlah_data": total["c"], "total_royalti": total["t"]}
