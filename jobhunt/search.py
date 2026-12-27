from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Tuple

from .filters import JobFilter, expand_roles, parse_since
from .models import Company, Job
from .sources import REGISTRY
from .store import Store

ROOT = Path(__file__).resolve().parent.parent
COMPANIES_FILE = ROOT / "data" / "companies.json"
DB_FILE = ROOT / "data" / "jobs.db"
RESULTS_DIR = ROOT / "results"
PREFS_FILE = ROOT / "data" / "preferences.json"
POLL_STATE = ROOT / "data" / "poll_state.json"
POLL_FRESH_MINUTES = 45  # a poll newer than this lets preference searches read the DB instead of fetching

MAX_KEYWORD_QUERIES = 4  # server-side searches per company for keyword-capable sources


def load_prefs() -> dict:
    return json.loads(PREFS_FILE.read_text()) if PREFS_FILE.exists() else {}


def location_tier(job: Job, priority: List[List[str]]) -> int:
    """Index of the first preferred-location group the job matches; len(priority) if none."""
    loc = job.location.lower() + (" remote" if job.remote else "")
    for i, group in enumerate(priority):
        if any(city in loc for city in group):
            return i
    return len(priority)


def load_companies(names=None, tags=None, sources=None) -> List[Company]:
    raw = json.loads(COMPANIES_FILE.read_text()) if COMPANIES_FILE.exists() else []
    out = []
    names = {n.lower() for n in names or []}
    for d in raw:
        c = Company.from_dict(d)
        if d.get("disabled"):
            continue
        if names and c.name.lower() not in names:
            continue
        if tags and not set(tags) & set(c.tags):
            continue
        if sources and c.source not in sources:
            continue
        out.append(c)
    return out


def fetch_company(company: Company, role: str = "", since: Optional[datetime] = None,
                  keywords: Optional[List[str]] = None) -> Tuple[Company, List[Job], str]:
    src_cls = REGISTRY.get(company.source)
    if not src_cls:
        return company, [], f"unknown source {company.source!r}"
    src = src_cls()
    try:
        if since and src.date_sorted:
            return company, src.fetch(company, since=since), ""
        if src.supports_keyword and role:
            seen = {}
            for kw in (keywords or expand_roles(role))[:MAX_KEYWORD_QUERIES]:
                for j in src.fetch(company, keyword=kw):
                    seen[j.uid] = j
            return company, list(seen.values()), ""
        return company, src.fetch(company), ""
    except Exception as e:
        return company, [], str(e)[:200]


def run_search(flt: JobFilter, role: str, companies: List[Company], workers: int = 16, priority=None, keywords=None):
    """Fetch all companies in parallel, record everything in the store, return (matches, errors, stats)."""
    store = Store(DB_FILE)
    matches, errors, fetched, new = [], {}, 0, 0
    with ThreadPoolExecutor(workers) as ex:
        since = flt.cutoff()
        for company, jobs, err in ex.map(lambda c: fetch_company(c, role, since, keywords), companies):
            if err:
                errors[company.name] = err
                continue
            fetched += len(jobs)
            new += store.upsert(jobs)
            for j in jobs:
                if flt.match(j):
                    matches.append((j, store.status_of(j.uid)))
    oldest = datetime.min.replace(tzinfo=timezone.utc)
    matches.sort(key=lambda m: m[0].posted_at or m[0].first_seen or oldest, reverse=True)
    if priority:  # stable sort: preferred cities first, newest first within each tier
        matches.sort(key=lambda m: location_tier(m[0], priority))
    return matches, errors, {"companies": len(companies), "fetched": fetched, "new_since_last_run": new}


def poll_state() -> dict:
    return json.loads(POLL_STATE.read_text()) if POLL_STATE.exists() else {}


def cached_search(flt: JobFilter, companies: List[Company], priority=None):
    """Like run_search, but reads the jobs the background poller stored. Returns None if the poll is stale
    or doesn't cover the requested window, so the caller can fetch live instead."""
    st = poll_state()
    if not st.get("finished_at"):
        return None
    finished = datetime.fromisoformat(st["finished_at"])
    age_min = (datetime.now(timezone.utc) - finished).total_seconds() / 60
    window = parse_since(st.get("since"))
    if age_min > POLL_FRESH_MINUTES or (flt.since and window and flt.since > window):
        return None
    names = {c.name for c in companies}
    rows = [(j, s) for j, s in Store(DB_FILE).seen_since(st["started_at"]) if j.company in names]
    matches = [m for m in rows if flt.match(m[0])]
    oldest = datetime.min.replace(tzinfo=timezone.utc)
    matches.sort(key=lambda m: m[0].posted_at or m[0].first_seen or oldest, reverse=True)
    if priority:
        matches.sort(key=lambda m: location_tier(m[0], priority))
    errors = {k: v for k, v in st.get("errors", {}).items() if k in names}
    return matches, errors, {"companies": len(companies), "fetched": len(rows), "new_since_last_run": st.get("new", 0),
                             "cached_minutes": int(age_min)}


def dedupe(matches):
    """Collapse reposts of one role (same company + title + location under different req IDs); keeps the first,
    i.e. the best-ranked. Returns (kept, collapsed_count)."""
    seen, kept = set(), []
    for m in matches:
        j = m[0]
        key = (j.company.lower(), " ".join(j.title.lower().split()), " ".join(j.location.lower().split()))
        if key in seen:
            continue
        seen.add(key)
        kept.append(m)
    return kept, len(matches) - len(kept)


def error_summary(errors: dict, companies: List[Company]) -> List[str]:
    """Failure lines grouped by ATS. A failing Workday board (e.g. its POST search blocked by a guard hook)
    silently removes its jobs, so those get a loud line of their own."""
    by_src = {}
    src_of = {c.name: c.source for c in companies}
    for name, err in errors.items():
        by_src.setdefault(src_of.get(name, "?"), []).append(f"{name}: {err[:80]}")
    total = {}
    for c in companies:
        total[c.source] = total.get(c.source, 0) + 1
    lines = []
    for src, errs in sorted(by_src.items(), key=lambda kv: kv[0] != "workday"):
        blocked = sum(any(w in e.lower() for w in ("403", "blocked", "denied", "forbidden")) for e in errs)
        head = f"{src}: {len(errs)}/{total.get(src, len(errs))} boards failed"
        if src == "workday":
            head = "WARNING " + head + " (their jobs are MISSING from these results"
            head += f"; {blocked} look blocked/forbidden)" if blocked else ")"
        lines.append(head + " | " + "; ".join(errs))
    return lines


def save_results(matches, query: dict) -> Path:
    RESULTS_DIR.mkdir(exist_ok=True)
    payload = {"query": query, "ran_at": datetime.now(timezone.utc).isoformat(),
               "jobs": [{**j.to_dict(), "status": s} for j, s in matches]}
    path = RESULTS_DIR / "latest.json"  # only the latest run is kept; it feeds the "Found Jobs" tab of Applications.xlsx
    path.write_text(json.dumps(payload, indent=2))
    return path
