"""TikTok direct post through the official Content Posting API.

Checked against developers.tiktok.com on 7 Dec 2026: creator info is queried first and the privacy level must be one
it offers; POST /v2/post/publish/video/init/ (source FILE_UPLOAD) returns a publish id and an upload address; the file
is sent with PUT and a Content-Range header; the result is read from /v2/post/publish/status/fetch/. TikTok states
that an app which has not passed its audit can only post privately, to a private account: this picks the most public
level TikTok offers and reports the one that was used. A film under 64 MB is sent as a single piece.
"""
from __future__ import annotations

import json
from pathlib import Path

from .connections import _json, allowed_host

API = "https://open.tiktokapis.com/v2/post/publish"
ORDER = ("PUBLIC_TO_EVERYONE", "FOLLOWER_OF_CREATOR", "MUTUAL_FOLLOW_FRIENDS", "SELF_ONLY")
PIECE = 10_000_000


def publish(token: dict, path: Path, meta: dict, send) -> dict:
    data = Path(path).read_bytes()
    auth = {"Authorization": "Bearer " + token["access_token"], "Content-Type": "application/json; charset=UTF-8"}
    status, _, raw = send("POST", API + "/creator_info/query/", auth, b"{}")
    options = (_json(raw).get("data") or {}).get("privacy_level_options") or []
    if status != 200 or not options:
        return _failed(status, raw)
    privacy = next((p for p in ORDER if p in options), options[0])
    size = len(data)
    chunk, count = (size, 1) if size <= 64_000_000 else (PIECE, size // PIECE)      # the last piece carries the remainder
    title = (meta["title"] + " " + " ".join(meta.get("hashtags", []))).strip()[:2000]
    status, _, raw = send("POST", API + "/video/init/", auth, json.dumps({
        "post_info": {"title": title, "privacy_level": privacy, "disable_duet": False, "disable_comment": False, "disable_stitch": False},
        "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk, "total_chunk_count": count}}).encode())
    got = _json(raw).get("data") or {}
    if status != 200 or not got.get("publish_id") or not allowed_host(str(got.get("upload_url") or ""), ("tiktokapis.com",)):
        return _failed(status, raw)
    for i in range(count):
        first = i * chunk
        last = size - 1 if i == count - 1 else first + chunk - 1
        status, _, raw = send("PUT", got["upload_url"], {"Content-Type": "video/mp4", "Content-Length": str(last - first + 1), "Content-Range": f"bytes {first}-{last}/{size}"}, data[first:last + 1])
        if status not in (201, 206):
            return {**_failed(status, raw), "remote_id": got["publish_id"]}
    out = check(token, got["publish_id"], send)
    out["visibility"] = privacy
    if out["state"] == "PUBLISHED_PUBLIC" and privacy != "PUBLIC_TO_EVERYONE":
        out["state"] = "PRIVATE_ONLY"
    return out


def check(token: dict, remote_id: str, send) -> dict:
    auth = {"Authorization": "Bearer " + token["access_token"], "Content-Type": "application/json; charset=UTF-8"}
    status, _, raw = send("POST", API + "/status/fetch/", auth, json.dumps({"publish_id": remote_id}).encode())
    got = _json(raw).get("data") or {}
    if status != 200:
        return {"state": "PROCESSING", "remote_id": remote_id, "detail": f"status not readable yet (HTTP {status})"}
    if got.get("status") == "PUBLISH_COMPLETE":
        ids = got.get("publicaly_available_post_id") or got.get("publicly_available_post_id") or []
        return {"state": "PUBLISHED_PUBLIC" if ids else "PRIVATE_ONLY", "remote_id": remote_id, "url": None,
                "detail": f"post id {ids[0]}" if ids else "posted, not publicly visible"}
    if got.get("status") == "FAILED":
        return {"state": "FAILED_FINAL", "remote_id": remote_id, "detail": str(got.get("fail_reason") or "TikTok rejected the post")[:160]}
    return {"state": "PROCESSING", "remote_id": remote_id, "detail": str(got.get("status") or "processing")[:60]}


def _failed(status: int, raw: bytes) -> dict:
    err = _json(raw).get("error")
    code = str(err.get("code") if isinstance(err, dict) else "")[:60]
    state = ("AUTH_REQUIRED" if status == 401 or "access_token" in code else "RATE_LIMITED" if status == 429 or "rate_limit" in code or "spam_risk" in code
             else "POLICY_HOLD" if "unaudited" in code or "privacy" in code else "FAILED_RETRYABLE" if status >= 500 else "FAILED_FINAL")
    return {"state": state, "detail": f"HTTP {status} {code}".strip()}
