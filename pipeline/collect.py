"""Step 1: collect new papers from every source into data/store.json.

Free: uses Crossref (journals), RSS feeds (working papers, Vox, Quanta,
Nature, Science) and the World Bank documents API. No AI involved.
"""
import json
import re
import time
import urllib.parse
from datetime import timedelta

import feedparser

from common import (STORE, clean_text, http_get, load_json, load_sources,
                    now_iso, paper_id, save_json, today_local)

JUNK_TITLES = re.compile(
    r"^(front matter|back matter|issue information|editorial board|masthead|"
    r"table of contents|erratum|corrigendum|correction|retraction|cover|"
    r"index|in this issue|referees|reviewers|announcements?|report of the|"
    r"minutes of|in other journals|this week in|editors'? choice|"
    r"introduction to (the |this )?special (issue|section)|editorial\b|preface|acknowledg|call for papers)",
    re.I,
)
KEEP_DAYS = 120


def _date_parts(dp):
    try:
        parts = dp["date-parts"][0]
        y, m, d = (parts + [1, 1])[:3]
        return f"{y:04d}-{m:02d}-{d:02d}"
    except Exception:
        return None


def from_crossref(src, since):
    # Two passes: papers newly registered (often "forthcoming" / just accepted)
    # and papers whose official publication date is recent (new issues).
    out, seen = [], set()
    for date_filter in ("from-created-date", "from-pub-date"):
        for it in _crossref_pass(src, f"{date_filter}:{since}"):
            if it["doi"] not in seen:
                seen.add(it["doi"])
                out.append(it)
        time.sleep(1)
    return out


def _crossref_pass(src, filt):
    rows, out, cursor = 100, [], "*"
    if not src.get("any_type"):
        filt += ",type:journal-article"
    for _ in range(5):  # at most 500 items per source per pass
        url = (f"https://api.crossref.org/journals/{src['issn']}/works?"
               + urllib.parse.urlencode({
                   "filter": filt, "rows": rows, "cursor": cursor,
                   "select": "DOI,title,author,abstract,created,published,URL,type",
               }))
        msg = json.loads(http_get(url))["message"]
        for it in msg["items"]:
            title = clean_text((it.get("title") or [""])[0])
            if not title or JUNK_TITLES.match(title):
                continue
            authors = []
            for a in it.get("author", [])[:12]:
                name = " ".join(x for x in [a.get("given"), a.get("family")] if x) or a.get("name")
                if name:
                    authors.append(name)
            out.append({
                "key": it["DOI"].lower(),
                "doi": it["DOI"].lower(),
                "title": title,
                "authors": authors,
                "abstract": clean_text(it.get("abstract")),
                "url": f"https://doi.org/{it['DOI']}",
                "published": _date_parts(it.get("published") or it.get("created") or {}),
            })
        if len(msg["items"]) < rows:
            break
        cursor = msg.get("next-cursor")
        time.sleep(1)
    return out


def from_rss(src, since):
    feed = feedparser.parse(http_get(src["url"], accept="application/rss+xml, application/xml, */*"))
    out = []
    for e in feed.entries:
        link = e.get("link", "")
        if src.get("link_must_contain") and src["link_must_contain"] not in link:
            continue
        title = clean_text(e.get("title"))
        if not title or JUNK_TITLES.match(title):
            continue
        doi = (e.get("prism_doi") or e.get("dc_identifier") or "").replace("doi:", "").strip().lower()
        if not doi.startswith("10."):
            m = re.search(r"(10\.\d{4,9}/[^\s?#]+)", link)
            doi = m.group(1).lower() if m else ""
        summary = clean_text(e.get("summary") or e.get("description"))
        # Some feeds repeat the citation instead of an abstract; drop very short ones.
        if len(summary) < 120:
            summary = ""
        names = [a.get("name") for a in e.get("authors", []) if a.get("name")] or [e.get("author") or ""]
        authors = [x.strip() for n in names for x in re.split(r",|;| and |&", n) if x.strip()]
        pub = None
        if e.get("published_parsed"):
            pub = time.strftime("%Y-%m-%d", e.published_parsed)
        elif e.get("updated_parsed"):
            pub = time.strftime("%Y-%m-%d", e.updated_parsed)
        out.append({
            "key": doi or link,
            "doi": doi,
            "title": title,
            "authors": authors[:12],
            "abstract": summary,
            "url": link or (f"https://doi.org/{doi}" if doi else ""),
            "published": pub,
        })
    return out


def from_worldbank(src, since):
    url = ("https://search.worldbank.org/api/v3/wds?" + urllib.parse.urlencode({
        "format": "json", "docty_exact": "Policy Research Working Paper",
        "rows": 50, "os": 0, "srt": "docdt", "order": "desc",
        "fl": "display_title,docdt,url,abstracts,authr,pdfurl",
    }))
    docs = json.loads(http_get(url)).get("documents", {})
    out = []
    for k, d in docs.items():
        if not isinstance(d, dict) or "display_title" not in d:
            continue
        if (d.get("docdt") or "")[:10] < since:
            continue
        abstract = d.get("abstracts")
        if isinstance(abstract, dict):
            abstract = abstract.get("cdata!", "")
        authors = d.get("authr") or []
        if isinstance(authors, str):
            authors = [authors]
        link = d.get("url") or d.get("pdfurl") or ""
        out.append({
            "key": link or k,
            "doi": "",
            "title": clean_text(d["display_title"]),
            "authors": [clean_text(a) for a in authors][:12],
            "abstract": clean_text(abstract),
            "url": link,
            "published": (d.get("docdt") or "")[:10] or None,
        })
    return out


FETCHERS = {"crossref": from_crossref, "rss": from_rss, "worldbank": from_worldbank}


def collect():
    sources, _ = load_sources()
    store = load_json(STORE, {"papers": {}, "source_status": {}})
    papers, status = store["papers"], store["source_status"]
    today = today_local()
    first_run = not papers
    since = (today - timedelta(days=21 if first_run else 4)).isoformat()
    added = 0

    for src in sources:
        try:
            items = FETCHERS[src["kind"]](src, since)
            new_here = 0
            for it in items:
                pid = paper_id(it.pop("key"))
                if pid in papers:
                    # keep the record fresh (e.g. abstract appeared later)
                    if it["abstract"] and not papers[pid].get("abstract"):
                        papers[pid]["abstract"] = it["abstract"]
                    continue
                it.update({"id": pid, "source": src["id"], "group": src["group"],
                           "first_seen": today.isoformat()})
                papers[pid] = it
                new_here += 1
            added += new_here
            status[src["id"]] = {"ok": True, "checked": now_iso(), "new": new_here, "seen": len(items)}
            print(f"  {src['short']:<10} {len(items):>4} found, {new_here:>3} new")
        except Exception as e:
            status[src["id"]] = {"ok": False, "checked": now_iso(), "error": str(e)[:200]}
            print(f"  {src['short']:<10} FAILED: {e}")
        time.sleep(1.2 if src["kind"] == "crossref" else 0.3)

    # forget papers older than KEEP_DAYS (stories that were written stay in data/stories)
    cutoff = (today - timedelta(days=KEEP_DAYS)).isoformat()
    for pid in [p for p, v in papers.items() if v["first_seen"] < cutoff]:
        del papers[pid]

    store["updated"] = now_iso()
    save_json(STORE, store)
    print(f"Collected {added} new papers ({len(papers)} in store).")
    return added


if __name__ == "__main__":
    collect()
