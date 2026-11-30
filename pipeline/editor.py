"""Step 2: choose today's papers and write plain-English stories about them.

- Ranks recent papers against config/interests.json (free).
- If an ANTHROPIC_API_KEY is set, Claude acts as the editor (picks the
  Flagship + featured papers from the top candidates) and the writer
  (findings / methodology / implications for a general reader).
- Without a key, the top-ranked papers are featured with their abstracts.
- Your own picks in picks.txt are always written up.
"""
import json
import os
import re
import urllib.parse
from datetime import timedelta

from common import (EDITIONS, STORE, STORIES, clean_text, http_get, load_interests,
                    load_json, load_sources, now_iso, paper_id, save_json, today_local, ROOT)

# ---- Models (change here) -------------------------------------------------
EDITOR_MODEL = "claude-opus-5-5"     # picks the day's papers
WRITER_MODEL = "claude-opus-5-5"     # writes each story
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# ---------------------------------------------------------------------------

PICKS_FILE = ROOT / "picks.txt"
PICKS_DONE = ROOT / "data" / "picks_done.json"


def _client():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    import anthropic
    return anthropic.Anthropic()


# ---------------------------------------------------------------- ranking --
def score(paper, interests, boosts):
    text_t = paper["title"].lower()
    text_a = (paper.get("abstract") or "").lower()
    s = 0.0
    for kw, w in interests.get("keywords", {}).items():
        if kw in text_t:
            s += 2 * w
        elif kw in text_a:
            s += w
    s = min(s, 30)
    s += 2 * boosts.get(paper["source"], 0)
    if paper.get("abstract"):
        s += 3
    return s


def openalex_abstract(doi):
    """Many Elsevier journals don't share abstracts with Crossref; try OpenAlex."""
    try:
        w = json.loads(http_get("https://api.openalex.org/works/doi:" + urllib.parse.quote(doi), timeout=20))
        inv = w.get("abstract_inverted_index") or {}
        if not inv:
            return ""
        pos = sorted((i, word) for word, idx in inv.items() for i in idx)
        return clean_text(" ".join(word for _, word in pos))
    except Exception:
        return ""


def candidates(store, interests, boosts, exclude, days=3):
    since = (today_local() - timedelta(days=days)).isoformat()
    pool = [p for p in store["papers"].values()
            if p["first_seen"] >= since and p["id"] not in exclude]
    pool.sort(key=lambda p: score(p, interests, boosts), reverse=True)
    pool = pool[: interests.get("candidates_for_ai_editor", 30) + 10]
    # try to fill in missing abstracts for the strongest candidates
    tries = 0
    for p in pool:
        if not p.get("abstract") and p.get("doi") and tries < 12:
            tries += 1
            p["abstract"] = openalex_abstract(p["doi"])
    # a story needs something to work from
    pool = [p for p in pool if len(p.get("abstract") or "") >= 200]
    return pool[: interests.get("candidates_for_ai_editor", 30)]


# ------------------------------------------------------------- AI editor --
EDITOR_SYSTEM = """You are the editor of The Bridge, a news site that explains new academic research to curious general readers. The site leans toward economics, but also covers science, mathematics and operations research.

Each day you choose one Flagship Paper of the Day and a few featured papers from a list of candidates. Choose papers that:
- answer a question a non-specialist would care about, with stakes for people's lives, policy or how we understand the world;
- match the reader profile you are given;
- have an abstract that says clearly what was found;
- together make a varied front page (avoid two papers on the same narrow topic, and try not to take more than two from one source).

The Flagship should be the single most interesting, well-evidenced and explainable paper of the day."""

EDITOR_SCHEMA = {
    "type": "object",
    "properties": {
        "picks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "role": {"type": "string", "enum": ["flagship", "featured"]},
                    "why": {"type": "string"},
                },
                "required": ["id", "role", "why"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["picks"],
    "additionalProperties": False,
}


def _call_json(client, model, system, user, schema, effort, max_tokens=16000):
    """One Claude call that returns JSON matching `schema` (or None)."""
    resp = client.beta.messages.create(
        model=model,
        max_tokens=max_tokens,
        betas=[FALLBACK_BETA],
        fallbacks="default",
        system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
    )
    if resp.stop_reason == "refusal":
        print("    declined:", getattr(resp.stop_details, "category", None))
        return None
    if resp.stop_reason == "max_tokens":
        print("    ran out of room; skipped")
        return None
    text = next((b.text for b in resp.content if b.type == "text"), None)
    return json.loads(text) if text else None


def ai_pick(client, pool, interests, sources_by_id, n_featured):
    lines = []
    for p in pool:
        src = sources_by_id[p["source"]]["name"]
        lines.append(f"[{p['id']}] ({src}) {p['title']}\n    {p['abstract'][:900]}")
    user = (f"Reader profile: {interests.get('profile', '')}\n\n"
            f"Choose exactly 1 flagship and {n_featured} featured papers (all different) "
            f"from these {len(pool)} candidates. Use the ids in square brackets.\n\n" + "\n\n".join(lines))
    out = _call_json(client, EDITOR_MODEL, EDITOR_SYSTEM, user, EDITOR_SCHEMA, effort="low")
    if not out:
        return None
    valid = {p["id"] for p in pool}
    picks = [x for x in out["picks"] if x["id"] in valid]
    seen, uniq = set(), []
    for x in picks:
        if x["id"] not in seen:
            seen.add(x["id"])
            uniq.append(x)
    if not any(x["role"] == "flagship" for x in uniq) and uniq:
        uniq[0]["role"] = "flagship"
    return uniq


def rule_pick(pool, n_featured):
    picks, per_source = [], {}
    for p in pool:
        if per_source.get(p["source"], 0) >= 2:
            continue
        per_source[p["source"]] = per_source.get(p["source"], 0) + 1
        picks.append({"id": p["id"], "role": "flagship" if not picks else "featured",
                      "why": "Top match for your interests"})
        if len(picks) >= n_featured + 1:
            break
    return picks


# ------------------------------------------------------------- AI writer --
WRITER_SYSTEM = """You write for The Bridge, a news site that explains new academic research to curious readers with no specialist training, in the spirit of a good newspaper science or economics desk.

Rules:
- Work only from the paper information provided (title, authors, journal, abstract). Do not invent numbers, data sources, countries, methods or results that are not stated or clearly implied. If the abstract doesn't say something, leave it out or say the abstract doesn't specify.
- Be accurate about strength of evidence: say "suggests" or "finds" as the paper does; flag when a result is a model, simulation, theory or working paper not yet peer reviewed.
- Plain English. Explain any technical term the first time, or put it in the glossary. Short sentences. No hype, no clickbait, no exclamation marks.
- The headline should be a clear newspaper headline about the finding (not the paper title). The dek is one sentence under the headline.
- big_number: a single striking number taken from the abstract with a short label, or empty strings if the abstract has none.
- For methodology, explain the research design the way you'd explain it to a friend (e.g. "They compared villages that got roads with similar villages that hadn't yet").
"""

FLAGSHIP_EXTRA = """
This is the Flagship Paper of the Day, so go deeper: write the deep_dive as 4-6 paragraphs telling the story of the question, the approach and the result; give 3-4 step-by-step methodology steps; and add 3 thoughtful questions a reader might ask, each with a short honest answer based on the paper information (say when the abstract can't answer it)."""

STORY_SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string"},
        "dek": {"type": "string"},
        "topic_tags": {"type": "array", "items": {"type": "string"}},
        "quick_take": {"type": "string"},
        "big_number": {
            "type": "object",
            "properties": {"value": {"type": "string"}, "label": {"type": "string"}},
            "required": ["value", "label"], "additionalProperties": False,
        },
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"point": {"type": "string"}, "detail": {"type": "string"}},
                "required": ["point", "detail"], "additionalProperties": False,
            },
        },
        "methodology": {
            "type": "object",
            "properties": {
                "design": {"type": "string"},
                "summary": {"type": "string"},
                "data": {"type": "string"},
                "steps": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["design", "summary", "data", "steps"], "additionalProperties": False,
        },
        "implications": {
            "type": "object",
            "properties": {
                "for_people": {"type": "string"},
                "for_policy": {"type": "string"},
                "for_research": {"type": "string"},
            },
            "required": ["for_people", "for_policy", "for_research"], "additionalProperties": False,
        },
        "caveats": {"type": "array", "items": {"type": "string"}},
        "glossary": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"term": {"type": "string"}, "definition": {"type": "string"}},
                "required": ["term", "definition"], "additionalProperties": False,
            },
        },
        "deep_dive": {"type": "array", "items": {"type": "string"}},
        "reader_questions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"q": {"type": "string"}, "a": {"type": "string"}},
                "required": ["q", "a"], "additionalProperties": False,
            },
        },
    },
    "required": ["headline", "dek", "topic_tags", "quick_take", "big_number", "findings",
                 "methodology", "implications", "caveats", "glossary", "deep_dive", "reader_questions"],
    "additionalProperties": False,
}


def ai_write(client, paper, source, flagship):
    status = "working paper (not yet peer reviewed)" if source["group"] == "wp" else (
        "research explainer article" if source["group"] == "comm" else "peer-reviewed journal article")
    user = (f"Journal/source: {source['name']} ({status})\n"
            f"Title: {paper['title']}\n"
            f"Authors: {', '.join(paper.get('authors') or []) or 'not listed'}\n"
            f"Published: {paper.get('published') or 'unknown'}\n\n"
            f"Abstract:\n{paper['abstract']}\n\n"
            + ("Write the full Flagship story." if flagship else
               "Write a regular story: 2-4 findings, 0-2 methodology steps, leave deep_dive and reader_questions empty."))
    system = WRITER_SYSTEM + (FLAGSHIP_EXTRA if flagship else "")
    return _call_json(client, WRITER_MODEL, system, user, STORY_SCHEMA,
                      effort="high" if flagship else "medium")


# ----------------------------------------------------------------- picks --
def read_manual_picks():
    if not PICKS_FILE.exists():
        return []
    out = []
    for line in PICKS_FILE.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        out.append({"ref": parts[0], "flagship": any(x.lower() == "flagship" for x in parts[1:])})
    return out


def resolve_pick(ref, store, sources_by_id):
    """Find a manual pick in the store, or fetch it from Crossref by DOI."""
    ref_l = ref.lower()
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", ref_l)
    for p in store["papers"].values():
        if (doi.startswith("10.") and p.get("doi") == doi) or p.get("url", "").lower() == ref_l:
            return p
    if doi.startswith("10."):
        try:
            it = json.loads(http_get("https://api.crossref.org/works/" + urllib.parse.quote(doi)))["message"]
            issns = set(it.get("ISSN", []))
            src = next((s for s in sources_by_id.values() if s.get("issn") in issns), None)
            p = {
                "id": paper_id(doi), "doi": doi,
                "title": clean_text((it.get("title") or [""])[0]),
                "authors": [" ".join(x for x in [a.get("given"), a.get("family")] if x) for a in it.get("author", [])][:12],
                "abstract": clean_text(it.get("abstract")) or openalex_abstract(doi),
                "url": f"https://doi.org/{doi}",
                "published": None,
                "source": src["id"] if src else "other",
                "group": src["group"] if src else "econ",
                "first_seen": today_local().isoformat(),
            }
            store["papers"][p["id"]] = p
            return p
        except Exception as e:
            print("  could not look up pick", ref, e)
    return None


# ------------------------------------------------------------------ main --
def make_story_record(paper, role, why, story, model):
    return {
        "id": paper["id"], "role": role, "why": why, "paper": paper,
        "story": story, "model": model if story else None,
        "edition": today_local().isoformat(), "written_at": now_iso(),
    }


def run():
    sources, _ = load_sources()
    sources_by_id = {s["id"]: s for s in sources}
    sources_by_id.setdefault("other", {"id": "other", "name": "Other", "short": "Other", "group": "econ"})
    boosts = {s["id"]: s.get("boost", 0) for s in sources}
    interests = load_interests()
    store = load_json(STORE, {"papers": {}})
    client = _client()
    today = today_local().isoformat()
    edition_path = EDITIONS / f"{today}.json"
    edition = load_json(edition_path, None)
    picks_done = set(load_json(PICKS_DONE, []))

    already = {f.stem for f in STORIES.glob("*.json")} if STORIES.exists() else set()

    if edition is None:
        n = interests.get("featured_per_day", 5)
        pool = candidates(store, interests, boosts, exclude=already)
        print(f"Editor: {len(pool)} candidates.")
        picks = None
        if client and pool:
            try:
                picks = ai_pick(client, pool, interests, sources_by_id, n)
            except Exception as e:
                print("  AI editor failed, using ranking instead:", e)
        if not picks:
            picks = rule_pick(pool, n)
        edition = {"date": today, "created": now_iso(), "picks": picks, "ai": bool(client)}

    # manual picks always get in
    for mp in read_manual_picks():
        if mp["ref"] in picks_done:
            continue
        p = resolve_pick(mp["ref"], store, sources_by_id)
        if not p:
            continue
        if mp["flagship"]:
            for x in edition["picks"]:
                if x["role"] == "flagship":
                    x["role"] = "featured"
        edition["picks"] = [x for x in edition["picks"] if x["id"] != p["id"]]
        edition["picks"].insert(0, {"id": p["id"], "role": "flagship" if mp["flagship"] else "featured",
                                    "why": "Editor's pick", "manual": True})
        picks_done.add(mp["ref"])

    # write (or upgrade) a story for every pick
    for x in edition["picks"]:
        rec_path = STORIES / f"{x['id']}.json"
        rec = load_json(rec_path, None)
        if rec and (rec.get("story") or not client) and rec.get("role") == x["role"]:
            continue
        paper = store["papers"].get(x["id"]) or (rec or {}).get("paper")
        if not paper:
            continue
        story = (rec or {}).get("story")
        if client and paper.get("abstract") and (not story or x["role"] == "flagship" and not story.get("deep_dive")):
            print(f"  writing {x['role']}: {paper['title'][:70]}")
            try:
                story = ai_write(client, paper, sources_by_id.get(paper["source"], sources_by_id["other"]),
                                 x["role"] == "flagship")
            except Exception as e:
                print("    writer failed:", e)
        new = make_story_record(paper, x["role"], x.get("why", ""), story, WRITER_MODEL)
        if rec:
            new["edition"] = rec.get("edition", new["edition"])
        save_json(rec_path, new)

    save_json(edition_path, edition)
    save_json(PICKS_DONE, sorted(picks_done))
    save_json(STORE, store)
    print(f"Edition {today}: {len(edition['picks'])} papers ({'AI' if client else 'no AI key: abstracts only'}).")


if __name__ == "__main__":
    run()
