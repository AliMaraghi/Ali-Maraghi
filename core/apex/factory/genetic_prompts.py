"""Prompt evolution: the script-writing style is a small genome, and the owner's star ratings are its fitness.

Each film is written with one genome (a choice per gene: how to open, tone, pacing, how to close). Once 20 films of the
current generation have been rated, the best genomes are kept and crossed, with occasional mutation, to make the next
generation, which is used from then on. Every generation is recorded, so the change is visible and reversible.

What can evolve is only a choice among the reviewed options below. The fixed rules of the script prompt (no invented
facts, no numbers, stay inside the idea) are not part of the genome and cannot change. View counts are stored for
published films but are not used as fitness yet: there are none, and views on different platforms are not comparable.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import time
from pathlib import Path

GENES = {
    "hook": {"question": "Open with a direct question the viewer wants answered.", "bold": "Open with one bold, plain statement.",
             "contrast": "Open by setting what people assume against what is actually so.", "scene": "Open inside a tiny everyday scene."},
    "voice": {"plain": "Use plain, concrete words.", "warm": "Sound warm, like advice to a friend.", "brisk": "Sound brisk and energetic."},
    "pace": {"punchy": "Keep sentences short and punchy.", "flowing": "Let each sentence lead into the next."},
    "close": {"follow": "End by inviting the viewer to follow for more.", "ask": "End with a question that invites a comment.", "takeaway": "End with one line to remember, then invite a follow."},
}
SIZE, NEEDED, MUTATION = 6, 20, 0.15


def _path(root) -> Path:
    return Path(root) / "runtime" / "settings" / "prompt_genomes.json"


def _make(generation: int, index: int, genes: dict) -> dict:
    tag = hashlib.sha256(json.dumps(genes, sort_keys=True).encode()).hexdigest()[:4]
    return {"id": f"g{generation}-{index}-{tag}", "genes": genes, "uses": 0}


def load(root, rng=None) -> dict:
    try:
        state = json.loads(_path(root).read_text(encoding="utf-8"))
        if state.get("genomes"):
            return state
    except (OSError, ValueError):
        pass
    rng = rng or random.Random(0)                                   # a fixed first generation: the same on every machine
    state = {"generation": 0, "genomes": [_make(0, i, {g: rng.choice(sorted(opts)) for g, opts in GENES.items()}) for i in range(SIZE)], "history": []}
    save(root, state)
    return state


def save(root, state: dict) -> None:
    path = _path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def pick(root) -> dict:
    """The least-used genome of the current generation, so every one gets films to be judged by."""
    state = load(root)
    genome = min(state["genomes"], key=lambda g: (g["uses"], g["id"]))
    genome["uses"] += 1
    save(root, state)
    return {"id": genome["id"], "genes": genome["genes"]}


def guidance(genes: dict) -> str:
    return " ".join(GENES[g][genes[g]] for g in GENES if genes.get(g) in GENES[g])


def ratings(root) -> dict:
    """{genome_id: [stars]} from the owner's ratings of films, keeping only the latest rating of each film."""
    latest = {}
    try:
        for line in open(Path(root) / "runtime" / "settings" / "ratings.jsonl", encoding="utf-8"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("kind") == "film" and r.get("prompt_version") and r.get("trace"):
                latest[r["trace"]] = r
    except OSError:
        pass
    out = {}
    for r in latest.values():
        out.setdefault(r["prompt_version"], []).append(int(r["stars"]))
    return out


def evolve(root, rng=None, now=None) -> dict | None:
    """Makes the next generation when enough films of this one are rated. Returns the history entry, or None."""
    state, scores = load(root), ratings(root)
    current = {g["id"]: scores.get(g["id"], []) for g in state["genomes"]}
    rated = sum(len(v) for v in current.values())
    if rated < NEEDED:
        return None
    rng = rng or random.Random()
    overall = sum(sum(v) for v in current.values()) / rated
    fitness = {gid: (sum(v) / len(v) if v else overall - 0.5) for gid, v in current.items()}     # an unrated genome is assumed slightly below average
    ranked = sorted(state["genomes"], key=lambda g: -fitness[g["id"]])
    parents, nxt = ranked[:3], state["generation"] + 1
    children = [dict(ranked[0]["genes"])]                           # the best one survives unchanged
    while len(children) < SIZE:
        a, b = rng.sample(parents, 2)
        child = {g: (a if rng.random() < 0.5 else b)["genes"][g] for g in GENES}
        for g in GENES:
            if rng.random() < MUTATION:
                child[g] = rng.choice(sorted(GENES[g]))
        children.append(child)
    entry = {"generation": state["generation"], "rated": rated, "mean_stars": round(overall, 2), "best": ranked[0]["id"], "best_mean": round(fitness[ranked[0]["id"]], 2),
             "at": time.time() if now is None else now, "retired": state["genomes"]}
    state = {"generation": nxt, "genomes": [_make(nxt, i, genes) for i, genes in enumerate(children)], "history": state["history"] + [entry]}
    save(root, state)
    return entry


def summary(root) -> dict:
    state, scores = load(root), ratings(root)
    rated = sum(len(scores.get(g["id"], [])) for g in state["genomes"])
    stars = [s for g in state["genomes"] for s in scores.get(g["id"], [])]
    return {"generation": state["generation"], "rated_this_generation": rated, "needed": NEEDED, "mean_stars_this_generation": round(sum(stars) / len(stars), 2) if stars else None,
            "genomes": [{"id": g["id"], "genes": g["genes"], "films": g["uses"], "ratings": len(scores.get(g["id"], [])),
                         "mean_stars": round(sum(scores[g["id"]]) / len(scores[g["id"]]), 2) if scores.get(g["id"]) else None} for g in state["genomes"]],
            "history": [{k: h[k] for k in ("generation", "rated", "mean_stars", "best", "best_mean", "at")} for h in state["history"]]}
