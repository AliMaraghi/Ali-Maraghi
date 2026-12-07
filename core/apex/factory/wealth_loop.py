"""The unattended loop, run by the existing background cycle every six hours:

    scan trends in ten languages -> group across languages -> sort by niche -> pick one -> factory line -> record

It makes at most one film per run and never repeats a topic. Publishing is the factory's last stage and happens only
on platforms the owner has connected and switched on. When no trend qualifies, it records that and makes nothing.
Earnings: nothing is estimated. A figure would need real view counts and the channel's own revenue rate; until both
exist the record carries null and says why.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from .. import global_trend_swarm, studio_factory
from . import genetic_prompts, global_trends, viral_engine
from .. import studio_publish as publishers

EVERY = 6 * 3600


def _used(root) -> list:
    try:
        return json.loads((Path(root) / "runtime" / "settings" / "wealth_used.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _remember(root, label: str) -> None:
    path = Path(root) / "runtime" / "settings" / "wealth_used.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps((_used(root) + [label.lower()])[-300:], ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def run(root, llm, fetch, make_film, now=None, previous=None) -> tuple:
    """Returns (wealth_record, trends_record, raw_rows, film_or_None). make_film(job) runs the factory line."""
    now = time.time() if now is None else now
    trends = global_trend_swarm.scan(fetch, previous, now)
    rows = trends.pop("_rows", [])
    base = {"event": "wealth_loop", "ran_at": now, "markets_ok": trends["markets_ok"], "markets": trends["markets"], "feeds_failed": trends["feeds_failed"],
            "earnings_estimate": None, "earnings_note": "not estimated: no published film has view counts yet"}
    evolved = genetic_prompts.evolve(root, now=now)
    if evolved:
        base["evolved"] = {k: evolved[k] for k in ("generation", "rated", "mean_stars", "best")}
    if not rows:
        return {**base, "status": "NO_DATA", "top": [], "selected": None}, trends, rows, None
    clusters = viral_engine.classify(global_trends.cluster(global_trends.to_english([r for r in rows if r["lang"] in global_trends.LANGUAGES], llm)), llm)
    top = [{k: c[k] for k in ("label", "languages", "markets", "volume", "virality_score", "cross_language", "niche", "niche_from", "cpm_tier", "sensitive", "short_lived")} for c in clusters[:5]]
    base.update(top=top, clusters=len(clusters), cross_language=sum(1 for c in clusters if c["cross_language"]))
    if publishers.paused(root):
        return {**base, "status": "PAUSED", "selected": None}, trends, rows, None
    choice = viral_engine.select(clusters, set(_used(root)))
    if choice is None:
        return {**base, "status": "NO_QUALIFYING_TREND", "selected": None, "detail": "no finance, tech or business trend is free of the sensitive and short-lived filters"}, trends, rows, None
    job = studio_factory.new_job(viral_engine.brief(choice), "en", now, source="wealth_loop")
    job.update(domain="video", niche=choice["niche"], topic=choice["label"])
    _remember(root, choice["label"])                                # claimed before the work: a crash cannot make the same film twice
    film = make_film(job)
    return {**base, "status": "FILM_" + film["status"], "selected": {k: choice[k] for k in ("label", "niche", "virality_score", "languages", "markets")},
            "job_id": job["job_id"], "hold_code": film.get("hold_code"), "publications": film.get("publications")}, trends, rows, film
