"""
app.py — Titik masuk aplikasi SCM Spotify (Flask).

Menjalankan:  python app.py      -> http://127.0.0.1:5000
"""
import time

from flask import Flask, g, jsonify, request
from werkzeug.exceptions import HTTPException

import config as config_module
from config import Config
from database import db as database
from routes import (dashboard, hr, integrations, license_purchases, licenses, mock, negotiations, oauth,
                    royalties, songs, suppliers)
from routes.common import caller_system


def create_app(overrides=None):
    app = Flask(__name__, static_folder="static", template_folder="templates")
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)
    app.config["JSON_SORT_KEYS"] = False
    app.json.sort_keys = False
    app.json.ensure_ascii = False
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024

    database.init_app(app)

    @app.context_processor
    def _template_flags():
        # True = pegawai untuk negosiasi dipilih HRM (form Buat negosiasi tidak menampilkan pilihan pegawai)
        return {"hrm_assign": bool(app.config["HRM_TASK_PATH"])}

    for bp in (dashboard.bp, suppliers.bp, songs.bp, licenses.bp, negotiations.bp, royalties.bp,
               license_purchases.bp, hr.bp, integrations.bp, oauth.bp):
        app.register_blueprint(bp)
    if app.config["MOCK_MODE"]:
        app.register_blueprint(mock.bp)

    # ---------------- logging otomatis semua request masuk ke /v1 dan /oauth -----------------
    @app.before_request
    def _start_timer():
        g.t0 = time.time()

    @app.after_request
    def _log_inbound(resp):
        if request.path.startswith(("/v1/", "/oauth/")) and request.path != "/v1/health":
            try:
                from services.integration_service import log_api
                ms = int((time.time() - g.get("t0", time.time())) * 1000)
                msg = g.get("log_msg") or ("Berhasil" if resp.status_code < 400 else "Gagal")
                log_api(database.get_db(), "MASUK", caller_system(), "SCM",
                        request.full_path.rstrip("?"), request.method, resp.status_code, msg, ms)
            except Exception as e:  # logging tidak boleh menggagalkan request
                app.logger.warning("Gagal mencatat log API: %s", e)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        return resp

    # ---------------- error handler JSON untuk API -----------------
    def _is_api():
        return request.path.startswith(("/v1/", "/api/", "/mock/", "/oauth/"))

    @app.errorhandler(HTTPException)
    def _http_error(e):
        if _is_api():
            return jsonify({"status": "error", "kode": e.code, "pesan": e.description, "error": e.description}), e.code
        return e

    @app.errorhandler(Exception)
    def _server_error(e):
        app.logger.exception("Error tidak terduga")
        if _is_api():
            return jsonify({"status": "error", "kode": 500, "error": "Terjadi kesalahan pada server SCM",
                            "pesan": "Terjadi kesalahan pada server SCM", "detail": str(e)}), 500
        return "Terjadi kesalahan pada server SCM", 500

    return app


app = create_app()

if __name__ == "__main__":
    cfg = app.config
    print("=" * 64)
    print(" SCM Spotify berjalan di  http://%s:%s" % (cfg["HOST"], cfg["PORT"]))
    show = lambda k: cfg[k] if k in config_module.GENERATED else "(lihat .env)"
    print(" Login Manager          : %s / %s" % (cfg["ADMIN_USERNAME"], show("ADMIN_PASSWORD")))
    print(" Login Pegawai          : sinta, budi / %s" % show("PEGAWAI_PASSWORD"))
    print(" Mode mock              : %s" % ("AKTIF" if cfg["MOCK_MODE"] else "nonaktif"))
    print(" Client OAuth (masuk)   : %s" % (", ".join(cfg["SCM_CLIENTS"]) or "belum diisi (SCM_CLIENTS)"))
    for label, prefix in (("Keuangan", "KEUANGAN"), ("HRM", "HRM"), ("CRM", "CRM")):
        mode = "OAuth" if cfg[f"{prefix}_CLIENT_SECRET"] else "token statis"
        print(" Auth ke %-15s: %s" % (label, mode))
    if config_module.GENERATED:
        print(" PERINGATAN: nilai berikut belum diisi di .env, dibuat acak sementara:")
        for k, v in config_module.GENERATED.items():
            if k != "SECRET_KEY":
                print(f"   {k} = {v}")
    print("=" * 64)
    # threaded=True wajib: mock CRM/Keuangan memanggil balik server ini sendiri
    app.run(host=cfg["HOST"], port=cfg["PORT"], debug=cfg["DEBUG"], threaded=True)
