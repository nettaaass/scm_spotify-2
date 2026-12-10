"""
services/money.py — Format nilai uang untuk API antar sistem.
"""


def rupiah(value):
    """Uang dikirim sebagai integer sesuai kontrak bersama (500000, bukan 500000.0).
    Nilai pecahan (mis. tarif 12.5/putar) tetap desimal agar tidak hilang."""
    v = float(value or 0)
    return int(v) if v.is_integer() else round(v, 2)
