"""
routes/oauth.py — Server token OAuth2 (grant client_credentials) untuk sistem lain yang memanggil SCM.

    POST /oauth/token
    body JSON atau form-urlencoded: grant_type=client_credentials, client_id, client_secret
    (HTTP Basic auth client_id:client_secret juga diterima)

Pasangan client yang valid dibaca dari .env SCM_CLIENTS (format crm:secret1,hrm:secret2,keuangan:secret3).
Token yang diterbitkan berlaku OAUTH_TOKEN_TTL detik (default 3600) dan diterima di semua /v1/*.
"""
from flask import Blueprint, current_app, g, jsonify, request

from routes.common import check_client, issue_client_token

bp = Blueprint("oauth", __name__, url_prefix="/oauth")


def _no_store(resp):
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["Pragma"] = "no-cache"
    return resp


def _oauth_error(error, description, code):
    g.log_msg = f"Token ditolak: {description}"
    resp = jsonify({"error": error, "error_description": description,
                    "status": "error", "kode": code, "pesan": description})
    resp.status_code = code
    return _no_store(resp)


@bp.post("/token")
def token():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = request.form.to_dict()
    client_id = str(data.get("client_id") or "").strip()
    client_secret = str(data.get("client_secret") or "").strip()
    basic = request.authorization
    if not client_id and basic and basic.type == "basic":
        client_id, client_secret = (basic.username or "").strip(), (basic.password or "").strip()

    grant_type = str(data.get("grant_type") or "client_credentials").strip()
    if grant_type != "client_credentials":
        return _oauth_error("unsupported_grant_type", "grant_type harus client_credentials", 400)
    if not client_id or not client_secret:
        return _oauth_error("invalid_request", "client_id dan client_secret wajib diisi", 400)
    if not check_client(client_id, client_secret):
        return _oauth_error("invalid_client", f"client_id atau client_secret salah ({client_id[:30]})", 401)

    ttl = current_app.config["OAUTH_TOKEN_TTL"]
    g.oauth_token_client = client_id
    g.log_msg = f"Token OAuth diterbitkan untuk client '{client_id}' (berlaku {ttl} detik)"
    return _no_store(jsonify({"access_token": issue_client_token(client_id),
                              "token_type": "Bearer", "expires_in": ttl}))
