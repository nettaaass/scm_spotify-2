"""
services/purchase_service.py — Data tagihan pembelian lisensi (hasil negosiasi berhasil).

Baris license_purchases dibuat otomatis saat Manager menyetujui negosiasi dengan
license_fee > 0. Pengajuan ke Keuangan memakai alur yang sama dengan royalti
(services/integration_service.submit_billing).
"""
from services.royalty_service import PAYMENT_STATUSES

PURCHASE_SELECT = """
SELECT b.*, p.name AS supplier_name, n.type AS negotiation_type, n.license_id AS old_license_id,
       l.start_date AS license_start_date, l.end_date AS license_end_date,
       l.territories AS license_territories, l.royalty_rate AS license_rate
FROM license_purchases b
JOIN suppliers p ON p.id = b.supplier_id
JOIN negotiations n ON n.id = b.negotiation_id
JOIN licenses l ON l.id = b.license_id
"""


def get_purchase(db, pid):
    r = db.execute(PURCHASE_SELECT + " WHERE b.id = ?", (pid,)).fetchone()
    return dict(r) if r else None


def summary(db):
    out = {s: {"jumlah": 0, "total": 0} for s in PAYMENT_STATUSES}
    for r in db.execute(
            "SELECT payment_status, COUNT(*) c, COALESCE(SUM(amount),0) t FROM license_purchases GROUP BY payment_status"):
        out[r["payment_status"]] = {"jumlah": r["c"], "total": r["t"]}
    total = db.execute("SELECT COUNT(*) c, COALESCE(SUM(amount),0) t FROM license_purchases").fetchone()
    return {"per_status": out, "jumlah_data": total["c"], "total_nominal": total["t"]}
