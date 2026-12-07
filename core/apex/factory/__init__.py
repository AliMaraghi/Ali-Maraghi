"""The factory: one ordered pipeline from a typed request to a saved, checked result.

    SCOUT -> BRAIN -> CRITIC -> STUDIO -> QC -> PUBLISH

Each stage writes its real state to runtime/studio/<task>/progress.json as it starts and finishes, so the dashboard
shows what is actually happening rather than a timer. A stage that cannot honestly pass stops the line with a code;
nothing downstream runs and no placeholder output is produced.

Today the line builds one product: the short film (domain "video"). Finance and dating requests are accepted and
answered with ROUTE_NOT_BUILT, pointing at their existing screens; they are not faked through this line.
The critic is a second, separate model call that must agree the script argues the idea (not its opposite) and stays
inside it; one repair is allowed, then the job is held.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from pathlib import Path

from .. import studio_factory

STAGES = ("SCOUT", "BRAIN", "CRITIC", "STUDIO", "QC", "PUBLISH")
DOMAINS = ("video", "finance", "dating")
CRITIC = ("You are a script editor checking a short video script against the IDEA it was written for. Answer on the first line with exactly "
          "PASS or FAIL. FAIL only if the script argues the opposite of the idea, is about a different subject, or states specific statistics, "
          "named people, named organisations or dated events as fact when they are not in the idea. General advice, examples and plain "
          "explanation of the idea are fine and must PASS. On the second line give the reason in one short sentence.")


def classify(text: str, domain: str | None) -> str:
    if domain in DOMAINS:
        return domain
    low = text.lower()
    if re.search(r"\b(budget|spend|spending|bank|mortgage|invest|tax)\b", low) and not re.search(r"\bvideo|film|reel|short\b", low):
        return "finance"
    if re.search(r"\b(dating|hinge|tinder|opener|match)\b", low) and not re.search(r"\bvideo|film|reel|short\b", low):
        return "dating"
    return "video"


class Line:
    """Progress file for one task. write() is atomic so the web service never reads half a file."""
    def __init__(self, folder: Path, task: dict, clock=time.time):
        self.folder, self.clock = folder, clock
        self.state = {"task_id": task["job_id"], "domain": task.get("domain", "video"), "brief": task["brief"], "state": "RUNNING",
                      "received_at": task["idea_received_at"], "stages": [{"stage": s, "state": "WAITING", "note": None, "ms": None} for s in STAGES]}
        folder.mkdir(parents=True, exist_ok=True)
        os.chmod(folder, 0o700)
        self.write()

    def write(self):
        self.state["updated_at"] = self.clock()
        tmp = self.folder / "progress.tmp"
        tmp.write_text(json.dumps(self.state, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.folder / "progress.json")

    def run(self, name: str, fn):
        row = self.state["stages"][STAGES.index(name)]
        row["state"] = "WORKING"
        self.write()
        t0 = self.clock()
        try:
            result, note = fn()
        except studio_factory.Hold as hold:
            row.update(state="STOPPED", note=str(hold)[:160], ms=round((self.clock() - t0) * 1000))
            self.state["state"] = "HELD"
            self.write()
            raise
        row.update(state="DONE", note=note, ms=round((self.clock() - t0) * 1000))
        self.write()
        return result

    def finish(self, state: str):
        self.state["state"] = state
        self.write()


def scout(db_path, brief: str) -> tuple:
    """Stored global-trend headlines that share a distinctive word with the idea. Read-only; never the network."""
    words = {w for w in re.findall(r"[a-z]{5,}", brief.lower())} - {"about", "video", "create", "their", "there", "which", "would", "could"}
    found = []
    if words and Path(db_path).is_file():
        try:
            db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
            try:
                for label, headline in db.execute("SELECT t.label, e.headline FROM studio_global_topic_evidence e JOIN studio_global_topics t USING (topic_id) "
                                                  "ORDER BY e.first_seen DESC LIMIT 800"):
                    if words & set(re.findall(r"[a-z]{5,}", (label + " " + headline).lower())):
                        found.append({"topic": label, "headline": headline})
                        if len(found) == 3:
                            break
            finally:
                db.close()
        except sqlite3.Error:
            found = []
    return found, (f"{len(found)} stored headline(s) relate to the idea" if found else "no stored evidence matches; the script must stay inside the idea itself")


def critique(llm, job: dict, lines: list) -> tuple:
    """(passed, reason). A model that does not answer PASS or FAIL counts as a failure to check, not as a pass."""
    try:
        out = str(llm(CRITIC, "IDEA: " + job["brief"] + "\nSCRIPT:\n" + "\n".join(lines), 80)).strip()
    except Exception as exc:                                       # noqa: BLE001
        return False, f"critic unavailable: {type(exc).__name__}"
    first = out.splitlines()[0].strip().upper() if out else ""
    reason = " ".join(out.splitlines()[1:]).strip()[:160] or "no reason given"
    if first.startswith("PASS"):
        return True, reason
    if first.startswith("FAIL"):
        return False, reason
    return False, "critic gave no clear verdict"


def run(task: dict, llm, root, narrate=None, ffmpeg=None, clock=time.time) -> dict:
    """Runs one task down the line and returns its receipt. Raises nothing: a held task returns status QUALITY_HOLD."""
    root = Path(root)
    task.setdefault("domain", "video")
    folder = root / "runtime" / "studio" / task["job_id"]
    line = Line(folder, task, clock)
    base = {"event": "studio_film", "job_id": task["job_id"], "domain": task["domain"], "brief": task["brief"], "language": task.get("language", "en"),
            "idea_received_at": task["idea_received_at"]}
    if task["domain"] != "video":
        line.state["stages"][0].update(state="STOPPED", note="ROUTE_NOT_BUILT")
        line.finish("HELD")
        return {**base, "status": "QUALITY_HOLD", "hold_code": f"ROUTE_NOT_BUILT: the {task['domain']} line is not connected to the factory yet; use its own screen", "pipeline": line.state["stages"]}
    try:
        evidence = line.run("SCOUT", lambda: scout(root / "runtime" / "kernel.sqlite3", task["brief"]))
        from . import genetic_prompts, viral_engine
        genome = genetic_prompts.pick(root)
        system = viral_engine.system_prompt(task.get("language", "en"), genome["genes"])
        lines = line.run("BRAIN", lambda: (lambda l: (l, f"{len(l)} lines written with style {genome['id']}"))(studio_factory.write_script(llm, task, system)))

        def critic():
            nonlocal lines
            ok, why = critique(llm, task, lines)
            if ok:
                return True, "passed first time: " + why
            repaired, shape = None, None
            for _ in range(2):                                     # a rewrite in the wrong shape is a formatting miss, retried once; it is not a second editorial repair
                try:
                    repaired = studio_factory.write_script(lambda s, u, m: llm(s, u + "\nAn editor rejected the last draft because: " + why + "\nWrite it again and fix that.", m), task, system)
                    break
                except studio_factory.Hold as miss:
                    shape = str(miss)
            if repaired is None:
                raise studio_factory.Hold(f"CRITIC_REJECTED: {why} (the rewrite came back unusable: {shape})")
            ok2, why2 = critique(llm, task, repaired)
            if not ok2:
                raise studio_factory.Hold("CRITIC_REJECTED: " + why2)
            lines = repaired
            return True, "passed after one repair: " + why2
        line.run("CRITIC", critic)
        film = line.run("STUDIO", lambda: (lambda r: (r, f"{r['file']['duration']}s film, {'narrated' if r.get('narration') else 'silent'}"))(
            studio_factory.render(task, lines, root / "runtime" / "studio", ffmpeg=ffmpeg, narrate=narrate, clock=clock)))
        line.run("QC", lambda: (True, f"{film['file']['width']}x{film['file']['height']}, audio {film['file']['audio_codec']}, release: {film['release']['decision']}"))
        meta = viral_engine.metadata(llm, task, lines)

        def publish():
            from .. import studio_publish as publishers
            sent = publishers.publish_all(root, task["job_id"], folder / "film.mp4", film["sha256"], meta, clock())
            return sent, "; ".join(f"{p['platform']}: {p['state']}" + (f" ({p['detail']})" if p.get("detail") else "") for p in sent)[:400]
        sent = line.run("PUBLISH", publish)
    except studio_factory.Hold as hold:
        return {**base, "status": "QUALITY_HOLD", "hold_code": str(hold)[:200], "pipeline": line.state["stages"]}
    except Exception as exc:                                       # noqa: BLE001
        line.finish("FAILED")
        return {**base, "status": "FAILED", "hold_code": f"{type(exc).__name__}: {str(exc)[:160]}", "pipeline": line.state["stages"]}
    film.update(domain="video", evidence=evidence, pipeline=line.state["stages"], meta=meta, genome=genome, publications=sent)
    (folder / "receipt.json").write_text(json.dumps(film, ensure_ascii=False, indent=1), encoding="utf-8")
    line.finish("DONE")
    return film


def status(root, task_id: str) -> dict | None:
    if not re.fullmatch(r"film-\d{8}-\d{6}-[0-9a-f]{6}", task_id or ""):
        return None
    folder = Path(root) / "runtime" / "studio" / task_id
    try:
        out = json.loads((folder / "progress.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if out.get("state") == "DONE":
        try:
            r = json.loads((folder / "receipt.json").read_text(encoding="utf-8"))
            out["receipt"] = {k: r.get(k) for k in ("job_id", "status", "label", "brief", "language", "file", "idea_to_ready_s", "meta", "genome", "publications", "narration", "lines")}
        except (OSError, ValueError):
            pass
    return out
