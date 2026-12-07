"""Trends across the ten most used languages, grouped across languages.

Source: Google's public daily trending-search feeds for markets covering English, Chinese (Taiwan and Hong Kong: there
is no mainland feed), Hindi, Spanish, French, Arabic, Bengali, Russian, Portuguese and Indonesian. Brave Search is a
search engine, not a trend source, so it is not used to find trends.

To see that a topic is trending in several languages, each market's terms are put into plain English by the local
model (one call per market) and terms whose English forms share most of their words are grouped. The original term,
market and language of every member are kept. A group seen in more than one language scores higher. The score orders
the list; it is not a measured prediction of anything.
"""
from __future__ import annotations

import math
import re

from .. import global_trend_swarm

LANGUAGES = ("en", "zh", "hi", "es", "fr", "ar", "bn", "ru", "pt", "id")
PER_MARKET = 8
STOP = set("the a an of in on for to and or vs v at is new news live today what who how why with from by latest".split())
TRANSLATE = ("You translate search terms into short plain English. You get one term per line. Reply with exactly one line per term, "
             "in the same order, with only the English form and nothing else: no numbering, no notes.")


def _words(text: str) -> frozenset:
    return frozenset(w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 1)


def to_english(rows: list, llm) -> list:
    """Adds row['english'] to every row. A market whose translation does not come back line for line keeps its own terms."""
    by_market = {}
    for r in rows:
        by_market.setdefault(r["geo"], []).append(r)
    out = []
    for geo, group in by_market.items():
        group = sorted(group, key=lambda r: -r["traffic"])[:PER_MARKET]
        if group[0]["lang"] == "en" or llm is None:
            english = [r["term"] for r in group]
        else:
            try:
                lines = [re.sub(r"^[\s\-\*\d\.\)]+", "", l).strip() for l in str(llm(TRANSLATE, "\n".join(r["term"] for r in group), 200)).splitlines()]
                lines = [l for l in lines if l]
            except Exception:                                       # noqa: BLE001
                lines = []
            english = lines if len(lines) == len(group) else [r["term"] for r in group]
        out += [{**r, "english": e[:120], "translated": e != r["term"]} for r, e in zip(group, english)]
    return out


def cluster(rows: list) -> list:
    """Groups rows whose English forms share most of their words. Returns groups, best first."""
    groups = []
    for r in sorted(rows, key=lambda r: -r["traffic"]):
        words = _words(r["english"])
        home = None
        for g in groups:
            if words and g["words"] and (len(words & g["words"]) / len(words | g["words"]) >= 0.6 or (min(len(words), len(g["words"])) >= 2 and (words <= g["words"] or g["words"] <= words))):
                home = g
                break
        if home is None:
            home = {"label": r["english"], "words": words, "members": [], "news": []}
            groups.append(home)
        home["members"].append({"term": r["term"], "market": r["geo"], "language": r["lang"], "volume": r["traffic"]})
        home["news"] = (home["news"] + [n for n in r["news"] if n not in home["news"]])[:3]
    out = []
    for g in groups:
        langs = sorted({m["language"] for m in g["members"]})
        markets = sorted({m["market"] for m in g["members"]})
        volume = sum(m["volume"] for m in g["members"])
        text = g["label"] + " " + " ".join(g["news"])
        out.append({"label": g["label"], "members": g["members"], "languages": langs, "markets": markets, "volume": volume, "news": g["news"],
                    "cross_language": len(langs) > 1, "sensitive": bool(global_trend_swarm.AVOID.search(text)), "short_lived": bool(global_trend_swarm.FIXTURE.search(g["label"])),
                    "virality_score": round(math.log10(volume + 10) * (1 + 0.6 * (len(langs) - 1) + 0.2 * (len(markets) - len(langs))), 2)})
    return sorted(out, key=lambda c: -c["virality_score"])
