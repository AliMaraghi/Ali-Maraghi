"""Chooses which trend is worth a film, shapes the script, and writes the title, description and hashtags.

Niche: a trend is given a niche only when its own words (or its headline) support it; the local model can lower that
rating or choose between supported niches, never raise one on its own. "High" simply means one of the four advertiser-heavy niches; no CPM or revenue figure
is claimed. Films are made unattended only for finance, tech and business; health trends are listed but not selected.
Script shape: line one is the hook, the middle lines carry the value, the last line is the call to action.
Hashtags are the model's suggestions checked for shape; nothing here knows their real traffic.
"""
from __future__ import annotations

import re

from .. import studio_factory
from . import genetic_prompts

NICHES = ("finance", "tech", "business", "health")
UNATTENDED = ("finance", "tech", "business")
KEYWORDS = {"finance": r"\b(bitcoin|crypto|stock|stocks|shares|inflation|interest rate|mortgage|tax|bank|market|economy|dollar|gold price)\b",
            "tech": r"\b(ai|artificial intelligence|iphone|android|app|chip|nvidia|openai|chatgpt|robot|software|google|apple|microsoft|tesla|startup)\b",
            "business": r"\b(company|ceo|merger|layoffs|earnings|ipo|retail|brand|startup|acquisition)\b",
            "health": r"\b(health|diet|vaccine|virus|sleep|fitness|mental health|disease)\b"}
SORT = ("You sort topics. You get numbered topics. Reply with one line per topic in the form 'number: word' where the word is exactly one of: "
        "finance, tech, business, health, other. Choose 'other' for sport, celebrities, entertainment, politics and anything unclear.")
META = ("You write the listing for a short vertical video. Reply with exactly three lines and nothing else. Line 1: a title under 70 characters. "
        "Line 2: one plain sentence describing the video. Line 3: five hashtags separated by spaces. Use only what the script says.")


def classify(clusters: list, llm, top: int = 20) -> list:
    head = clusters[:top]
    answers = {}
    if llm is not None and head:
        try:
            raw = str(llm(SORT, "\n".join(f"{i + 1}: {c['label']}" + (f" ({c['news'][0]})" if c["news"] else "") for i, c in enumerate(head)), 200))
            for m in re.finditer(r"(\d+)\s*[:\-]\s*([a-z]+)", raw.lower()):
                if m.group(2) in NICHES + ("other",):
                    answers[int(m.group(1)) - 1] = m.group(2)
        except Exception:                                           # noqa: BLE001
            answers = {}
    for i, c in enumerate(clusters):
        text = (c["label"] + " " + " ".join(c["news"])).lower()
        keyword = next((n for n in NICHES if re.search(KEYWORDS[n], text)), "other")
        said = answers.get(i) if i < top else None
        # A niche needs evidence in the words themselves. The model may only lower a rating (to "other") or pick between niches the
        # words support; its first live run called three football fixtures finance, tech and business.
        c["niche"] = "other" if said == "other" or keyword == "other" else (said if said and re.search(KEYWORDS[said], text) else keyword)
        c["niche_from"] = "model and keywords" if said and said == c["niche"] else "keywords"
        c["cpm_tier"] = "high" if c["niche"] in NICHES else "low"
    return clusters


def select(clusters: list, used: set) -> dict | None:
    for c in clusters:
        if c.get("niche") in UNATTENDED and not c["sensitive"] and not c["short_lived"] and c["label"].lower() not in used:
            return c
    return None


def brief(cluster: dict) -> str:
    text = cluster["label"] + (": " + cluster["news"][0] if cluster["news"] else "")
    return " ".join(text.split())[:560]


def system_prompt(language: str, genes: dict | None) -> str:
    shape = (" Structure: line one is the hook and must grab attention in the first three seconds; the middle lines each give the viewer something useful; "
             "the last line is the call to action.")
    return studio_factory.SCRIPT_PROMPT[language] + shape + (" Style: " + genetic_prompts.guidance(genes) if genes else "")


def metadata(llm, job: dict, lines: list) -> dict:
    """{title, description, hashtags[5], source}. Falls back to plain text from the idea when the model's answer is unusable."""
    fallback = {"title": job["brief"][:70], "description": lines[0][:200], "hashtags": ["#Shorts", "#Explained", "#Learn", "#Ideas", "#Daily"], "source": "fallback"}
    if llm is None:
        return fallback
    try:
        out = [l.strip() for l in str(llm(META, "IDEA: " + job["brief"] + "\nSCRIPT:\n" + "\n".join(lines), 160)).splitlines() if l.strip()]
    except Exception:                                               # noqa: BLE001
        return fallback
    if len(out) < 3:
        return fallback
    title = re.sub(r"^(title|line 1)\s*[:\-]\s*", "", out[0], flags=re.I).strip('"“” ')
    desc = re.sub(r"^(description|line 2)\s*[:\-]\s*", "", out[1], flags=re.I).strip('"“” ')
    tags = [t for t in re.findall(r"#[A-Za-z][A-Za-z0-9]{1,29}", out[2])][:5]
    if not 8 <= len(title) <= 90 or not 10 <= len(desc) <= 300 or len(tags) != 5 or re.search(r"https?://", title + desc):
        return fallback
    return {"title": title, "description": desc, "hashtags": tags, "source": "model"}
