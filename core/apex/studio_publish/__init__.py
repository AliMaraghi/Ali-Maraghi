"""The publish step: sends one finished film to each connected platform whose auto-publish switch is on.

Each platform is independent: a missing sign-in, a switched-off platform or a failure on one never stops the others,
and nothing here raises. Before anything is sent, the intent is written to the publications table keyed by film and
platform, so a restart or a second run can never post the same film twice; if a send times out after it may have
reached the platform, the row is marked OUTCOME_UNKNOWN and is not retried blindly.
"""
from __future__ import annotations

import socket
import time
import urllib.error
from pathlib import Path

from . import connections, instagram, tiktok, youtube

MODULES = {"youtube": youtube, "instagram": instagram, "tiktok": tiktok}
NAMES = {"youtube": "YouTube", "instagram": "Instagram", "tiktok": "TikTok"}
DAILY_CAP = 4
DONE = ("SUBMITTING", "ACCEPTED", "PROCESSING", "PUBLISHED_PUBLIC", "PRIVATE_ONLY", "OUTCOME_UNKNOWN")


def paused(root) -> bool:
    return (Path(root) / "runtime" / "settings" / "factory_paused").is_file()


def _write(db, job_id, platform, sha, now, result, attempts=None):
    with db:
        db.execute("INSERT INTO studio_publications (job_id, platform, artifact_sha256, state, remote_id, url, visibility, detail, attempts, views, updated_at) "
                   "VALUES (?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(job_id, platform) DO UPDATE SET state=excluded.state, remote_id=COALESCE(excluded.remote_id, remote_id), "
                   "url=COALESCE(excluded.url, url), visibility=COALESCE(excluded.visibility, visibility), detail=excluded.detail, "
                   "attempts=COALESCE(?, attempts), views=COALESCE(excluded.views, views), updated_at=excluded.updated_at",
                   (job_id, platform, sha, result["state"], result.get("remote_id"), result.get("url"), result.get("visibility"), result.get("detail"),
                    attempts or 0, result.get("views"), now, attempts))


def publish_all(root, job_id: str, film: Path, sha: str, meta: dict, now=None, send=connections.http) -> list:
    now = time.time() if now is None else now
    results = []
    try:
        states = {c["platform"]: c for c in connections.status(root)}
        db = connections._open(root)
    except Exception as exc:                                        # noqa: BLE001 - the factory must not stop because publishing cannot start
        return [{"platform": p, "state": "SKIPPED", "detail": f"publishing unavailable: {type(exc).__name__}"} for p in connections.PLATFORMS]
    try:
        for platform in connections.PLATFORMS:
            conn, name = states[platform], NAMES[platform]
            prior = db.execute("SELECT state, artifact_sha256, attempts, url, visibility FROM studio_publications WHERE job_id=? AND platform=?", (job_id, platform)).fetchone()
            if paused(root):
                results.append({"platform": platform, "state": "SKIPPED", "detail": "the factory is paused"})
            elif conn["state"] != "CONNECTED":
                results.append({"platform": platform, "state": "SKIPPED", "detail": f"Missing {name} Token"})
            elif not conn["auto_publish"]:
                results.append({"platform": platform, "state": "SKIPPED", "detail": f"auto-publish is off for {name}"})
            elif prior and prior[0] in DONE:
                results.append({"platform": platform, "state": prior[0], "url": prior[3], "visibility": prior[4], "detail": "already sent; not sent again"})
            elif prior and prior[1] != sha:
                results.append({"platform": platform, "state": "SKIPPED", "detail": "the film changed after it was first sent; a changed film needs a new job"})
            elif db.execute("SELECT COUNT(*) FROM studio_publications WHERE platform=? AND updated_at>? AND state IN ('ACCEPTED','PROCESSING','PUBLISHED_PUBLIC','PRIVATE_ONLY')",
                            (platform, now - 86400)).fetchone()[0] >= DAILY_CAP:
                results.append({"platform": platform, "state": "SKIPPED", "detail": f"daily limit of {DAILY_CAP} posts reached for {name}"})
            else:
                attempts = (prior[2] if prior else 0) + 1
                _write(db, job_id, platform, sha, now, {"state": "SUBMITTING", "detail": "sending"}, attempts)      # intent first, then the request
                try:
                    token = connections.access_token(root, platform, now, send)
                    result = MODULES[platform].publish(token, film, meta, send)
                except connections.Standby as exc:
                    result = {"state": "AUTH_REQUIRED", "detail": str(exc)[:160]}
                except (socket.timeout, TimeoutError, urllib.error.URLError, ConnectionError) as exc:
                    result = {"state": "OUTCOME_UNKNOWN", "detail": f"the connection dropped while sending ({type(exc).__name__}); checked later, not resent"}
                except Exception as exc:                            # noqa: BLE001
                    result = {"state": "FAILED_RETRYABLE", "detail": f"{type(exc).__name__}: {str(exc)[:120]}"}
                _write(db, job_id, platform, sha, now, result)
                results.append({"platform": platform, **result})
        return results
    finally:
        db.close()


def reconcile(root, now=None, send=connections.http, limit=10) -> list:
    """Re-reads films still processing (and view counts of published YouTube films). Bounded; never raises."""
    now = time.time() if now is None else now
    changed = []
    try:
        db = connections._open(root)
    except Exception:                                               # noqa: BLE001
        return changed
    try:
        rows = db.execute("SELECT job_id, platform, artifact_sha256, state, remote_id FROM studio_publications WHERE remote_id IS NOT NULL AND "
                          "(state IN ('PROCESSING','ACCEPTED') OR (platform='youtube' AND state='PUBLISHED_PUBLIC')) ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
        for job_id, platform, sha, state, remote in rows:
            try:
                result = MODULES[platform].check(connections.access_token(root, platform, now, send), remote, send)
            except Exception:                                       # noqa: BLE001 - try again next time
                continue
            _write(db, job_id, platform, sha, now, result)
            if result["state"] != state:
                changed.append({"job_id": job_id, "platform": platform, "state": result["state"]})
        return changed
    finally:
        db.close()


def recent(root, limit=12) -> list:
    try:
        db = connections._open(root)
    except Exception:                                               # noqa: BLE001
        return []
    try:
        return [dict(zip(("job_id", "platform", "state", "url", "visibility", "detail", "views", "updated_at"), r)) for r in
                db.execute("SELECT job_id, platform, state, url, visibility, detail, views, updated_at FROM studio_publications ORDER BY updated_at DESC LIMIT ?", (limit,))]
    finally:
        db.close()
