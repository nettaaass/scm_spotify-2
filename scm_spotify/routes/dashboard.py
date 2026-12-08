"""
routes/dashboard.py — Halaman web (login + menu sesuai peran), data ringkasan dashboard, log API, status koneksi.
"""
from functools import wraps

from flask import (Blueprint, current_app, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash

from database.db import get_db, rows
from routes.common import ROLE_LABEL, current_user, login_or_token_required, ok, require_role
from services import license_service as ls
from services.integration_service import connection_status
from services.purchase_service import summary as purchase_summary
from services.royalty_service import summary

bp = Blueprint("dashboard", __name__)

PAGES = {
    "dashboard": ("dashboard.html", "Dashboard"),
    "suppliers": ("suppliers.html", "Data Pemasok"),
    "catalog": ("catalog.html", "Katalog Lagu"),
    "contracts": ("contracts.html", "Kontrak Lisensi"),
    "negotiations": ("negotiations.html", "Negosiasi Kontrak"),
    "royalties": ("royalties.html", "Perhitungan Royalti"),
    "purchases": ("purchases.html", "Pembelian Lisensi"),
    "leave": ("leave.html", "Cuti"),
    "payroll": ("payroll.html", "Gaji Saya"),
    "logs": ("logs.html", "Log API"),
}


def login_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if not session.get("user_id") or not current_user():
            return redirect(url_for("dashboard.login", next=request.path))
        return f(*a, **kw)
    return wrapper


@bp.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        u = request.form.get("username", "").strip()
        p = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE username=?", (u,)).fetchone()
        if user and not user["active"]:
            error = "Akun dinonaktifkan, hubungi Manager"
        elif user and check_password_hash(user["password_hash"], p):
            session.clear()
            session["user_id"] = user["id"]
            session["role"] = user["role"]
            session["full_name"] = user["full_name"]
            nxt = request.args.get("next") or "/"
            return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else "/")
        error = error or "Username atau password salah"
    return render_template("login.html", error=error)


@bp.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("dashboard.login"))


@bp.get("/")
@login_required
def home():
    return page("dashboard")


@bp.get("/<name>")
@login_required
def page(name):
    if name not in PAGES:
        return render_template("base.html", page="404", title="Halaman tidak ditemukan"), 404
    tpl, title = PAGES[name]
    u = current_user()
    return render_template(tpl, page=name, title=title, mock_mode=current_app.config["MOCK_MODE"],
                           user=u, role=u["role"], role_label=ROLE_LABEL.get(u["role"], u["role"]))


# ----------------------------------------------------------------- data API untuk dashboard
@bp.get("/api/dashboard")
@login_or_token_required
def dashboard_data():
    db = get_db()
    ls.refresh_statuses(db)
    country = (request.args.get("negara") or "ID").upper()
    count = lambda sql, *p: db.execute(sql, p).fetchone()[0]
    lic_status = {r["status"]: r["c"] for r in db.execute("SELECT status, COUNT(*) c FROM licenses GROUP BY status")}

    avail = {"tersedia": 0, "tidak_tersedia": 0}
    try:
        country = ls.normalize_country(country)
    except ValueError:
        country = "ID"
    for s in db.execute("SELECT id FROM songs"):
        res = ls.check_availability(db, s["id"], country)
        avail["tersedia" if res["tersedia"] else "tidak_tersedia"] += 1

    attention = [ls.enrich_license(r) for r in db.execute(
        """SELECT l.*, p.name AS supplier_name,
              (SELECT n.id FROM negotiations n WHERE n.license_id=l.id ORDER BY n.created_at DESC, n.id DESC LIMIT 1) AS negotiation_id,
              (SELECT n.status FROM negotiations n WHERE n.license_id=l.id ORDER BY n.created_at DESC, n.id DESC LIMIT 1) AS negotiation_status
           FROM licenses l JOIN suppliers p ON p.id=l.supplier_id
           ORDER BY CASE l.status WHEN 'hampir habis' THEN 0 WHEN 'kedaluwarsa' THEN 1 ELSE 2 END,
                    date(l.end_date) LIMIT 6""")]

    u = current_user()
    neg_sql = "SELECT status, COUNT(*) c FROM negotiations"
    neg_params = ()
    if u["role"] != "manager":
        neg_sql += " WHERE assigned_to=?"
        neg_params = (u["id"],)
    neg = {r["status"]: r["c"] for r in db.execute(neg_sql + " GROUP BY status", neg_params)}
    ps = purchase_summary(db)
    waiting = [ps["per_status"][k] for k in ("belum diajukan", "gagal kirim", "diajukan", "diproses")]

    return ok({
        "total_pemasok": count("SELECT COUNT(*) FROM suppliers"),
        "pemasok_aktif": count("SELECT COUNT(*) FROM suppliers WHERE status='aktif'"),
        "total_lagu": count("SELECT COUNT(*) FROM songs"),
        "kontrak": {
            "aktif": lic_status.get("aktif", 0), "hampir_habis": lic_status.get("hampir habis", 0),
            "kedaluwarsa": lic_status.get("kedaluwarsa", 0), "belum_berlaku": lic_status.get("belum berlaku", 0),
            "total": sum(lic_status.values()),
        },
        "ambang_hampir_habis": current_app.config["LICENSE_EXPIRING_DAYS"],
        "royalti": summary(db),
        "negosiasi": {
            "aktif": sum(neg.get(k, 0) for k in ("ditugaskan", "berlangsung", "menunggu persetujuan")),
            "menunggu_persetujuan": neg.get("menunggu persetujuan", 0),
            "ditugaskan": neg.get("ditugaskan", 0), "berlangsung": neg.get("berlangsung", 0),
            "berhasil": neg.get("berhasil", 0), "gagal": neg.get("gagal", 0),
        },
        "pembelian_lisensi": {
            "menunggu_jumlah": sum(w["jumlah"] for w in waiting),
            "menunggu_total": sum(w["total"] for w in waiting),
            "belum_diajukan": ps["per_status"]["belum diajukan"]["jumlah"] + ps["per_status"]["gagal kirim"]["jumlah"],
            "dibayar_total": ps["per_status"]["dibayar"]["total"],
        },
        "ketersediaan": {"negara": country, **avail},
        "kontrak_perhatian": attention,
        "aktivitas": rows(db.execute("SELECT * FROM activities ORDER BY id DESC LIMIT 8")),
        "log_terbaru": rows(db.execute("SELECT * FROM api_logs ORDER BY id DESC LIMIT 6")),
    })


@bp.get("/api/connections")
@login_or_token_required
def connections():
    return ok(connection_status(get_db()))


@bp.get("/api/logs")
@login_or_token_required
def logs():
    sql, params = "SELECT * FROM api_logs WHERE 1=1", []
    d = (request.args.get("direction") or "").upper()
    if d in ("MASUK", "KELUAR"):
        sql += " AND direction=?"
        params.append(d)
    system = (request.args.get("system") or "").strip()
    if system:
        sql += " AND (sender LIKE ? OR receiver LIKE ?)"
        params += [f"{system}%", f"{system}%"]
    if request.args.get("errors") in ("1", "true"):
        sql += " AND (status_code IS NULL OR status_code >= 400)"
    try:
        limit = min(max(int(request.args.get("limit", 200)), 1), 1000)
    except ValueError:
        limit = 200
    data = rows(get_db().execute(sql + " ORDER BY id DESC LIMIT ?", [*params, limit]))
    return ok(data, total=len(data))


@bp.delete("/api/logs")
@require_role("manager")
def clear_logs():
    db = get_db()
    db.execute("DELETE FROM api_logs")
    db.commit()
    return ok(message="Log API dibersihkan")
