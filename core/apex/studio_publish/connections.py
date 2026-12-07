"""Account connections for publishing: one click per platform once that platform knows APEX as an app.

Each platform issues tokens only to a registered app (a client id and secret). Google already knows APEX (the same app
that reads Gmail); Meta and TikTok need the owner's app details entered once. After that, "Connect" sends the browser
to the platform's own login page, the callback stores the tokens, and refresh happens here without the owner.

Everything secret (app secret, access and refresh tokens) is kept in one encrypted column of the existing SQLite file;
the key lives in a separate private file, so a copy of the database alone reveals nothing. Nothing in this module
returns a secret to the dashboard. Requests go only to the platforms' own hosts.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import sqlite3
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from cryptography.fernet import Fernet, InvalidToken

from .. import studio_schema

PLATFORMS = ("youtube", "instagram", "tiktok")
REDIRECT_HOSTS = ("ui.apexcorelab.uk", "localhost:8000")
META = "v25.0"
SPEC = {
    "youtube": {"auth": "https://accounts.google.com/o/oauth2/v2/auth", "token": "https://oauth2.googleapis.com/token", "id": "client_id",
                "scope": "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly",
                "extra": {"access_type": "offline", "prompt": "consent"}},
    "instagram": {"auth": f"https://www.facebook.com/{META}/dialog/oauth", "token": f"https://graph.facebook.com/{META}/oauth/access_token", "id": "client_id",
                  "scope": "instagram_basic,instagram_content_publish,pages_show_list,pages_read_engagement,business_management", "extra": {}},
    "tiktok": {"auth": "https://www.tiktok.com/v2/auth/authorize/", "token": "https://open.tiktokapis.com/v2/oauth/token/", "id": "client_key",
               "scope": "user.info.basic,video.publish", "extra": {}},
}
NEEDS = {
    "youtube": "Google must allow this address as a sign-in return address for the APEX app, and the YouTube Data API must be switched on for it.",
    "instagram": "Meta needs an app for APEX (app id and secret) and an Instagram professional account linked to a Facebook Page.",
    "tiktok": "TikTok needs an app for APEX (client key and secret) with the Content Posting API added.",
}
GOOGLE_CONFIG = Path("/etc/apex/google-runtime.json")


class Standby(Exception):
    """The platform cannot be used yet; the message says what is missing. Not an error state."""


def http(method, url, headers=None, body=None, timeout=60):
    """(status, headers, bytes). HTTP errors come back as a status; network failures raise."""
    req = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read(5_000_000)
    except urllib.error.HTTPError as exc:
        return exc.code, {k.lower(): v for k, v in exc.headers.items()}, exc.read(200_000)


def _json(raw: bytes) -> dict:
    try:
        out = json.loads(raw.decode("utf-8", "replace") or "{}")
    except ValueError:
        return {}
    return out if isinstance(out, dict) else {}


def _cipher(root) -> Fernet:
    path = Path(root) / "runtime" / "settings" / "connections.key"
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(handle, "wb") as out:
            out.write(Fernet.generate_key())
    return Fernet(path.read_bytes().strip())


def _open(root) -> sqlite3.Connection:
    db_path = Path(root) / "runtime" / "kernel.sqlite3"
    if studio_schema.missing(db_path):
        studio_schema.apply(db_path, Path(root) / "runtime" / "recovery")
    return sqlite3.connect(str(db_path), timeout=15)


def _load(db, root, platform) -> tuple:
    row = db.execute("SELECT secret, account, state, auto_publish, detail, updated_at FROM studio_connections WHERE platform=?", (platform,)).fetchone()
    if not row:
        return None, {}
    try:
        secret = json.loads(_cipher(root).decrypt(row[0])) if row[0] else {}
    except (InvalidToken, ValueError):
        secret = {}
    return {"account": row[1], "state": row[2], "auto_publish": bool(row[3]), "detail": row[4], "updated_at": row[5]}, secret


def _save(db, root, platform, secret, state, now, account=None, detail=None):
    blob = _cipher(root).encrypt(json.dumps(secret).encode())
    with db:
        db.execute("INSERT INTO studio_connections (platform, secret, account, state, auto_publish, detail, updated_at) VALUES (?,?,?,?,0,?,?) "
                   "ON CONFLICT(platform) DO UPDATE SET secret=excluded.secret, account=COALESCE(excluded.account, account), state=excluded.state, "
                   "detail=excluded.detail, updated_at=excluded.updated_at", (platform, blob, account, state, detail, now))


def _app(root, platform, secret) -> dict | None:
    app = secret.get("app")
    if app:
        return app
    if platform == "youtube":                                      # the Google app APEX already has
        try:
            cfg = json.loads(GOOGLE_CONFIG.read_text(encoding="utf-8"))
            return {"client_id": cfg["client_id"], "client_secret": cfg["client_secret"], "shared": True}
        except (OSError, ValueError, KeyError):
            return None
    return None


def save_app(root, platform, client_id, client_secret, now=None) -> None:
    if platform not in PLATFORMS:
        raise ValueError("unknown platform")
    for value in (client_id, client_secret):
        if not isinstance(value, str) or not 6 <= len(value.strip()) <= 400 or any(c.isspace() for c in value.strip()):
            raise ValueError("app id and secret must be 6-400 characters without spaces")
    now = time.time() if now is None else now
    db = _open(root)
    try:
        row, secret = _load(db, root, platform)
        secret["app"] = {"client_id": client_id.strip(), "client_secret": client_secret.strip()}
        _save(db, root, platform, secret, "CONNECTED" if secret.get("token") else "READY_TO_CONNECT", now)
    finally:
        db.close()


def _redirect(host, platform) -> str:
    if host not in REDIRECT_HOSTS:
        raise PermissionError("unexpected host")
    return f"{'http' if host.startswith('localhost') else 'https'}://{host}/api/auth/{platform}/callback"


def connect_url(root, platform, host, now=None) -> str:
    """The platform's own login address for this connection attempt. Raises Standby when no app is registered."""
    if platform not in PLATFORMS:
        raise ValueError("unknown platform")
    now = time.time() if now is None else now
    db = _open(root)
    try:
        row, secret = _load(db, root, platform)
        app = _app(root, platform, secret)
        if not app:
            raise Standby(NEEDS[platform])
        state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
        with db:
            db.execute("DELETE FROM studio_oauth_pending WHERE expires<=?", (now,))
            db.execute("INSERT INTO studio_oauth_pending VALUES (?,?,?,?)", (hashlib.sha256(state.encode()).hexdigest(), platform, verifier, now + 600))
    finally:
        db.close()
    spec = SPEC[platform]
    params = {spec["id"]: app["client_id"], "redirect_uri": _redirect(host, platform), "response_type": "code", "scope": spec["scope"], "state": state, **spec["extra"]}
    if platform == "youtube":
        params.update(code_challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode(), code_challenge_method="S256")
    return spec["auth"] + "?" + urlencode(params)


def _form(send, url, fields) -> dict:
    status, _, raw = send("POST", url, {"Content-Type": "application/x-www-form-urlencoded"}, urlencode(fields).encode())
    out = _json(raw)
    out["_status"] = status
    return out


def callback(root, platform, query: dict, host, now=None, send=http) -> dict:
    """Finishes a connection: checks the one-time state, swaps the code for tokens and stores them encrypted.
    Returns {"ok": bool, "state": ..., "detail": ...}; never returns a token."""
    now = time.time() if now is None else now
    if platform not in PLATFORMS:
        return {"ok": False, "state": "REJECTED", "detail": "unknown platform"}
    db = _open(root)
    try:
        key = hashlib.sha256(str(query.get("state") or "").encode()).hexdigest()
        pending = db.execute("SELECT verifier, expires FROM studio_oauth_pending WHERE state_hash=? AND platform=?", (key, platform)).fetchone()
        with db:
            db.execute("DELETE FROM studio_oauth_pending WHERE state_hash=?", (key,))
        if not pending or pending[1] < now:
            return {"ok": False, "state": "REJECTED", "detail": "this sign-in attempt is unknown or has expired; press Connect again"}
        if query.get("error") or not query.get("code"):
            return {"ok": False, "state": "DECLINED", "detail": str(query.get("error_description") or query.get("error") or "no code returned")[:200]}
        row, secret = _load(db, root, platform)
        app = _app(root, platform, secret)
        if not app:
            return {"ok": False, "state": "STANDBY", "detail": NEEDS[platform]}
        spec, redirect = SPEC[platform], _redirect(host, platform)
        fields = {spec["id"]: app["client_id"], "client_secret": app["client_secret"], "code": query["code"], "redirect_uri": redirect, "grant_type": "authorization_code"}
        if platform == "youtube":
            fields["code_verifier"] = pending[0]
        got = _form(send, spec["token"], fields)
        if got["_status"] != 200 or not got.get("access_token"):
            return {"ok": False, "state": "DECLINED", "detail": f"the platform refused the sign-in (HTTP {got['_status']}: {str(got.get('error') or got.get('error_description') or '')[:120]})"}
        account, detail, state = None, None, "CONNECTED"
        token = {"access_token": got["access_token"], "expires_at": now + int(got.get("expires_in") or 3600) - 120}
        if platform == "youtube":
            if not got.get("refresh_token"):
                return {"ok": False, "state": "DECLINED", "detail": "Google returned no long-term permission; press Connect again and approve every box"}
            token["refresh_token"] = got["refresh_token"]
            status, _, raw = send("GET", "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true", {"Authorization": "Bearer " + token["access_token"]}, None)
            items = _json(raw).get("items") or []
            if status == 200 and items:
                account = str(items[0].get("snippet", {}).get("title") or items[0].get("id"))[:80]
                token["channel_id"] = items[0].get("id")
            elif status == 403:
                state, detail = "NEEDS_ACCOUNT", "Signed in, but the YouTube Data API is not switched on for the APEX Google app yet"
            else:
                state, detail = "NEEDS_ACCOUNT", "Signed in, but this Google account has no YouTube channel"
        elif platform == "instagram":
            longer = _form(send, spec["token"], {"grant_type": "fb_exchange_token", "client_id": app["client_id"], "client_secret": app["client_secret"], "fb_exchange_token": got["access_token"]})
            user_token = longer.get("access_token") or got["access_token"]
            status, _, raw = send("GET", f"https://graph.facebook.com/{META}/me/accounts?" + urlencode({"fields": "name,access_token,instagram_business_account{id,username}", "access_token": user_token}), {}, None)
            page = next((p for p in (_json(raw).get("data") or []) if isinstance(p, dict) and p.get("instagram_business_account") and p.get("access_token")), None)
            if page:
                token = {"access_token": page["access_token"], "expires_at": None, "ig_user_id": page["instagram_business_account"]["id"]}
                account = "@" + str(page["instagram_business_account"].get("username") or page.get("name"))[:80]
            else:
                state, detail = "NEEDS_ACCOUNT", "Signed in, but no Instagram professional account linked to a Facebook Page was found"
        else:
            token.update(refresh_token=got.get("refresh_token"), open_id=got.get("open_id"))
            account = "TikTok " + str(got.get("open_id") or "")[:12]
        secret["token"] = token
        _save(db, root, platform, secret, state, now, account, detail)
        return {"ok": state == "CONNECTED", "state": state, "detail": detail}
    finally:
        db.close()


def access_token(root, platform, now=None, send=http) -> dict:
    """The stored token bundle with a currently valid access token, refreshing it when needed. Raises Standby otherwise."""
    now = time.time() if now is None else now
    db = _open(root)
    try:
        row, secret = _load(db, root, platform)
        token = secret.get("token")
        if not row or row["state"] != "CONNECTED" or not token:
            raise Standby(f"Missing {platform.capitalize()} token")
        if token.get("expires_at") is None or token["expires_at"] > now + 60:
            return token
        app, spec = _app(root, platform, secret), SPEC[platform]
        if not app or not token.get("refresh_token"):
            _save(db, root, platform, secret, "AUTH_REQUIRED", now, detail="The saved sign-in ran out; press Connect again")
            raise Standby(f"{platform.capitalize()} sign-in expired")
        got = _form(send, spec["token"], {spec["id"]: app["client_id"], "client_secret": app["client_secret"], "grant_type": "refresh_token", "refresh_token": token["refresh_token"]})
        if got["_status"] != 200 or not got.get("access_token"):
            if got["_status"] in (400, 401):                       # the platform withdrew the permission: only the owner can renew it
                _save(db, root, platform, secret, "AUTH_REQUIRED", now, detail="The platform no longer accepts the saved sign-in; press Connect again")
            raise Standby(f"{platform.capitalize()} token refresh failed (HTTP {got['_status']})")
        token.update(access_token=got["access_token"], expires_at=now + int(got.get("expires_in") or 3600) - 120)
        if got.get("refresh_token"):
            token["refresh_token"] = got["refresh_token"]
        secret["token"] = token
        _save(db, root, platform, secret, "CONNECTED", now)
        return token
    finally:
        db.close()


def status(root) -> list:
    """What the dashboard may show. No secret ever leaves this function."""
    db = _open(root)
    try:
        out = []
        for platform in PLATFORMS:
            row, secret = _load(db, root, platform)
            app = _app(root, platform, secret)
            state = (row or {}).get("state") if (row and secret.get("token")) or (row and row["state"] in ("AUTH_REQUIRED", "NEEDS_ACCOUNT")) else ("READY_TO_CONNECT" if app else "STANDBY")
            out.append({"platform": platform, "state": state, "account": (row or {}).get("account"), "auto_publish": bool((row or {}).get("auto_publish")),
                        "detail": (row or {}).get("detail") or (NEEDS[platform] if state == "STANDBY" else
                                                                (f"If Google answers 'redirect_uri_mismatch', its APEX app does not yet allow the return address https://{REDIRECT_HOSTS[0]}/api/auth/youtube/callback"
                                                                 if platform == "youtube" and state == "READY_TO_CONNECT" else None)), "app_registered": bool(app),
                        "app_shared_with_google_sign_in": bool(app and app.get("shared")), "updated_at": (row or {}).get("updated_at")})
        return out
    finally:
        db.close()


def set_auto(root, platform, on: bool, now=None) -> None:
    if platform not in PLATFORMS:
        raise ValueError("unknown platform")
    db = _open(root)
    try:
        with db:
            db.execute("INSERT INTO studio_connections (platform, state, auto_publish, updated_at) VALUES (?,?,?,?) ON CONFLICT(platform) DO UPDATE SET auto_publish=excluded.auto_publish",
                       (platform, "STANDBY", 1 if on else 0, time.time() if now is None else now))
    finally:
        db.close()


def disconnect(root, platform, now=None) -> None:
    db = _open(root)
    try:
        row, secret = _load(db, root, platform)
        secret.pop("token", None)
        _save(db, root, platform, secret, "READY_TO_CONNECT" if secret.get("app") else "STANDBY", time.time() if now is None else now, detail=None)
        with db:
            db.execute("UPDATE studio_connections SET auto_publish=0, account=NULL WHERE platform=?", (platform,))
    finally:
        db.close()


def allowed_host(url: str, suffixes: tuple) -> bool:
    """True when a platform-supplied upload address really belongs to that platform."""
    parts = urlsplit(url)
    return parts.scheme == "https" and any(parts.hostname == s or (parts.hostname or "").endswith("." + s) for s in suffixes)
