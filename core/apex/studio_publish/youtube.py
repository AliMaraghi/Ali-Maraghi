"""YouTube Shorts: resumable upload through the YouTube Data API v3, with the owner's stored sign-in.

Checked against developers.google.com on 7 Dec 2026: POST https://www.googleapis.com/upload/youtube/v3/videos
(uploadType=resumable, part=snippet,status) returns a session address; the file is then sent to that address and the
reply is the video resource. Google's pages disagree about apps that have not passed its audit: one says their uploads
are locked to private, a newer one says they are not. So this asks for "public" and reports what Google actually set.
"""
from __future__ import annotations

import json
from pathlib import Path

from .connections import _json, allowed_host

UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"
LIST = "https://www.googleapis.com/youtube/v3/videos?part=status,statistics&id="


def publish(token: dict, path: Path, meta: dict, send) -> dict:
    data = Path(path).read_bytes()
    tags = [h.lstrip("#") for h in meta.get("hashtags", [])][:10] + ["Shorts"]
    body = {"snippet": {"title": meta["title"][:95], "description": (meta.get("description", "") + "\n\n" + " ".join(meta.get("hashtags", [])) + " #Shorts").strip()[:4500],
                        "tags": tags, "categoryId": "22"},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
    auth = {"Authorization": "Bearer " + token["access_token"]}
    status, headers, raw = send("POST", UPLOAD, {**auth, "Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Type": "video/mp4",
                                                 "X-Upload-Content-Length": str(len(data))}, json.dumps(body).encode())
    session = headers.get("location")
    if status != 200 or not session or not allowed_host(session, ("googleapis.com",)):
        return _failed(status, raw)
    status, _, raw = send("PUT", session, {**auth, "Content-Type": "video/mp4", "Content-Length": str(len(data))}, data)
    video = _json(raw)
    if status not in (200, 201) or not video.get("id"):
        return _failed(status, raw)
    return _state(video)


def check(token: dict, remote_id: str, send) -> dict:
    status, _, raw = send("GET", LIST + remote_id, {"Authorization": "Bearer " + token["access_token"]}, None)
    items = _json(raw).get("items") or []
    if status != 200 or not items:
        return {"state": "PROCESSING", "detail": f"status not readable yet (HTTP {status})"}
    out = _state(items[0])
    views = (items[0].get("statistics") or {}).get("viewCount")
    out["views"] = int(views) if str(views or "").isdigit() else None
    return out


def _state(video: dict) -> dict:
    st = video.get("status") or {}
    privacy, upload = st.get("privacyStatus"), st.get("uploadStatus")
    if upload in ("failed", "rejected", "deleted"):
        state = "FAILED_FINAL"
    elif upload == "processed":
        state = "PUBLISHED_PUBLIC" if privacy == "public" else "PRIVATE_ONLY"
    else:
        state = "PROCESSING"
    return {"state": state, "remote_id": video.get("id"), "url": f"https://www.youtube.com/shorts/{video.get('id')}", "visibility": privacy,
            "detail": f"upload {upload}" + (f" ({st.get('rejectionReason') or st.get('failureReason')})" if upload in ("failed", "rejected") else "")}


def _failed(status: int, raw: bytes) -> dict:
    reason = str((_json(raw).get("error") or {}).get("message") if isinstance(_json(raw).get("error"), dict) else "")[:160]
    state = {401: "AUTH_REQUIRED", 403: "POLICY_HOLD", 429: "RATE_LIMITED"}.get(status, "FAILED_RETRYABLE" if status >= 500 else "FAILED_FINAL")
    return {"state": state, "detail": f"HTTP {status} {reason}".strip()}
