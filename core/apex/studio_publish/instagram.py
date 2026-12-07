"""Instagram Reels through Meta's Graph API, sending the file itself (resumable upload), so nothing has to be public.

Checked against developers.facebook.com on 7 Dec 2026: POST /<IG_USER_ID>/media (media_type=REELS,
upload_type=resumable) returns a container id and an upload address on rupload.facebook.com; the file goes there with
"Authorization: OAuth <token>", "offset" and "file_size" headers; the container is polled until FINISHED; then
POST /<IG_USER_ID>/media_publish. Meta notes resumable upload is for apps using Facebook Login for Business.
"""
from __future__ import annotations

import time
from pathlib import Path
from urllib.parse import urlencode

from .connections import META, _json, allowed_host

GRAPH = f"https://graph.facebook.com/{META}"


def publish(token: dict, path: Path, meta: dict, send, sleep=time.sleep) -> dict:
    data, ig, key = Path(path).read_bytes(), token["ig_user_id"], token["access_token"]
    caption = (meta["title"] + "\n\n" + meta.get("description", "") + "\n\n" + " ".join(meta.get("hashtags", []))).strip()[:2100]
    form = {"Content-Type": "application/x-www-form-urlencoded"}
    status, _, raw = send("POST", f"{GRAPH}/{ig}/media", form, urlencode({"media_type": "REELS", "upload_type": "resumable", "caption": caption, "access_token": key}).encode())
    box = _json(raw)
    if status != 200 or not box.get("id") or not allowed_host(str(box.get("uri") or ""), ("facebook.com",)):
        return _failed(status, raw)
    status, _, raw = send("POST", box["uri"], {"Authorization": "OAuth " + key, "offset": "0", "file_size": str(len(data)), "Content-Type": "application/octet-stream"}, data)
    if status != 200:
        return _failed(status, raw)
    for _ in range(18):                                             # Meta processes the film before it can be published
        status, _, raw = send("GET", f"{GRAPH}/{box['id']}?" + urlencode({"fields": "status_code", "access_token": key}), {}, None)
        code = _json(raw).get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            return {"state": "FAILED_FINAL", "remote_id": box["id"], "detail": f"Meta could not process the film ({code})"}
        sleep(5)
    else:
        return {"state": "PROCESSING", "remote_id": box["id"], "detail": "Meta is still processing the film; it is published on a later check"}
    return finish(token, box["id"], send)


def finish(token: dict, container: str, send) -> dict:
    ig, key = token["ig_user_id"], token["access_token"]
    status, _, raw = send("POST", f"{GRAPH}/{ig}/media_publish", {"Content-Type": "application/x-www-form-urlencoded"}, urlencode({"creation_id": container, "access_token": key}).encode())
    media = _json(raw).get("id")
    if status != 200 or not media:
        return _failed(status, raw)
    status, _, raw = send("GET", f"{GRAPH}/{media}?" + urlencode({"fields": "permalink", "access_token": key}), {}, None)
    link = _json(raw).get("permalink")
    return {"state": "PUBLISHED_PUBLIC" if link else "ACCEPTED", "remote_id": media, "url": link, "visibility": "public (link returned by Instagram)" if link else None,
            "detail": None if link else "published, but Instagram returned no link yet"}


def check(token: dict, remote_id: str, send) -> dict:
    status, _, raw = send("GET", f"{GRAPH}/{remote_id}?" + urlencode({"fields": "status_code", "access_token": token["access_token"]}), {}, None)
    code = _json(raw).get("status_code")
    if code == "FINISHED":
        return finish(token, remote_id, send)
    if code in ("ERROR", "EXPIRED"):
        return {"state": "FAILED_FINAL", "remote_id": remote_id, "detail": f"Meta could not process the film ({code})"}
    return {"state": "PROCESSING", "remote_id": remote_id, "detail": "still processing"}


def _failed(status: int, raw: bytes) -> dict:
    err = _json(raw).get("error")
    reason = str(err.get("message") if isinstance(err, dict) else "")[:160]
    code = err.get("code") if isinstance(err, dict) else None
    state = "AUTH_REQUIRED" if status == 401 or code == 190 else "RATE_LIMITED" if code in (4, 17, 32, 613) else "FAILED_RETRYABLE" if status >= 500 else "FAILED_FINAL"
    return {"state": state, "detail": f"HTTP {status} {reason}".strip()}
