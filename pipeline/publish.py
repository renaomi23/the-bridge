"""Step 3: turn the collected data into small files the website reads."""
from datetime import timedelta

from common import (DATA, EDITIONS, STORE, STORIES, load_json, load_sources, now_iso,
                    save_js, today_local)

SITE = DATA / "site"
WIRE_DAYS = 14


def shorten(text, n):
    if len(text) <= n:
        return text
    return text[:n].rsplit(" ", 1)[0].rstrip(",.;:") + "…"


def card(rec, sources_by_id):
    p, s = rec["paper"], rec.get("story") or {}
    src = sources_by_id.get(p["source"], {"name": "Other", "short": "Other"})
    return {
        "id": p["id"], "role": rec["role"], "edition": rec.get("edition"),
        "headline": s.get("headline") or p["title"],
        "dek": s.get("dek") or "",
        "quick_take": s.get("quick_take") or shorten(p.get("abstract") or "", 420),
        "tags": s.get("topic_tags") or [],
        "big_number": s.get("big_number") or {"value": "", "label": ""},
        "title": p["title"], "authors": p.get("authors", [])[:4],
        "source": p["source"], "source_name": src["name"], "source_short": src["short"],
        "group": p.get("group"), "url": p.get("url"), "has_story": bool(rec.get("story")),
    }


def publish():
    sources, groups = load_sources()
    sources_by_id = {s["id"]: s for s in sources}
    store = load_json(STORE, {"papers": {}, "source_status": {}})
    stories = {f.stem: load_json(f, None) for f in STORIES.glob("*.json")} if STORIES.exists() else {}

    # one data file per story (paper page)
    for sid, rec in stories.items():
        src = sources_by_id.get(rec["paper"]["source"], {"name": "Other", "short": "Other", "group": "econ"})
        save_js(SITE / "stories" / f"{sid}.js", "story", {**rec, "source": src})

    # editions, newest first
    editions = []
    for f in sorted(EDITIONS.glob("*.json"), reverse=True) if EDITIONS.exists() else []:
        ed = load_json(f, None)
        cards = [card(stories[x["id"]], sources_by_id) for x in ed["picks"] if x["id"] in stories]
        if cards:
            cards.sort(key=lambda c: c["role"] != "flagship")
            editions.append({"date": ed["date"], "cards": cards})

    latest = editions[0] if editions else {"date": today_local().isoformat(), "cards": []}
    older = [c for ed in editions[1:8] for c in ed["cards"]]

    status_ok = sum(1 for v in store.get("source_status", {}).values() if v.get("ok"))
    save_js(SITE / "front.js", "front", {
        "updated": store.get("updated") or now_iso(),
        "edition": latest,
        "recent": older,
        "groups": groups,
        "sources_ok": status_ok, "sources_total": len(sources),
    })

    # the wire: everything collected recently
    since = (today_local() - timedelta(days=WIRE_DAYS)).isoformat()
    wire = []
    for p in store["papers"].values():
        if p["first_seen"] < since:
            continue
        src = sources_by_id.get(p["source"], {"short": "Other", "name": "Other"})
        wire.append({
            "id": p["id"], "t": p["title"], "a": p.get("authors", [])[:3], "s": p["source"],
            "sn": src["short"], "g": p.get("group"), "d": p.get("published") or p["first_seen"],
            "f": p["first_seen"], "u": p.get("url"), "ab": (p.get("abstract") or "")[:900],
            "st": p["id"] in stories and bool(stories[p["id"]].get("story")),
        })
    today = today_local().isoformat()
    # newest additions first; journals sometimes give future issue dates, so cap at today
    wire.sort(key=lambda w: (w["f"], min(w["d"] or "", today)), reverse=True)
    save_js(SITE / "wire.js", "wire", {"updated": store.get("updated"), "items": wire, "groups": groups,
                                        "sources": [{"id": s["id"], "short": s["short"], "name": s["name"], "group": s["group"]} for s in sources]})

    save_js(SITE / "archive.js", "archive", {"editions": editions})
    save_js(SITE / "sources.js", "sources", {
        "groups": groups,
        "sources": [{**s, "status": store.get("source_status", {}).get(s["id"])} for s in sources],
    })
    print(f"Published: {len(editions)} editions, {len(stories)} stories, {len(wire)} papers on the wire.")


if __name__ == "__main__":
    publish()
