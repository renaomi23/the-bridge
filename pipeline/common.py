"""Shared helpers: paths, dates, JSON files and HTTP."""
import hashlib
import html
import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
    LOCAL_TZ = ZoneInfo("America/Chicago")
except Exception:  # pragma: no cover
    LOCAL_TZ = timezone(timedelta(hours=-6))

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
DATA = ROOT / "data"
STORE = DATA / "store.json"          # every paper collected (last ~120 days)
STORIES = DATA / "stories"           # one file per written-up paper
EDITIONS = DATA / "editions"         # one file per day

USER_AGENT = "TheBridge/1.0 (academic research digest; static site)"


def today_local():
    return datetime.now(LOCAL_TZ).date()


def now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def paper_id(key):
    return hashlib.sha1(key.strip().lower().encode()).hexdigest()[:12]


def clean_text(s):
    """Strip HTML/JATS tags and squeeze whitespace."""
    if not s:
        return ""
    s = re.sub(r"<jats:title>.*?</jats:title>", " ", s, flags=re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^(Abstract|ABSTRACT|Summary)[:.\s]+", "", s)
    return s


def load_json(path, default):
    path = Path(path)
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def save_js(path, key, obj):
    """Save data as a small JS file so the site also works when opened
    straight from Finder (browsers block fetch() on file:// pages)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"window.BRIDGE_DATA=window.BRIDGE_DATA||{{}};window.BRIDGE_DATA[{json.dumps(key)}]={body};\n")


def http_get(url, accept="application/json", tries=4, timeout=40):
    last = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(5 * (attempt + 1))
                continue
            raise
        except Exception as e:  # network hiccup
            last = e
            time.sleep(3 * (attempt + 1))
    raise last


def load_sources():
    cfg = load_json(CONFIG / "sources.json", {})
    return cfg["sources"], cfg["groups"]


def load_interests():
    return load_json(CONFIG / "interests.json", {})
