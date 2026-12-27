"""LinkedIn mode: newest LinkedIn jobs that fit the profile. Used ONLY when the user asks for the
"LinkedIn filter"; normal `search` never touches LinkedIn.

Safety rules (agreed with the user, 2026-11-18). Keep them when changing this file:
  1. Listings only, from outside the account: plain urllib with NO cookies, never from the logged-in browser.
     About 4 requests per run (2 OR-combined searches x 2 pages), a random 8-15 s pause between requests,
     a hard cap (MAX_REQUESTS), a full stop on 429/999 and a 45-minute cooldown afterwards.
  2. The JD is read in the logged-in browser on the normal page https://www.linkedin.com/jobs/view/<id>/, the same as
     clicking a job, and handed to `jobhunt linkedin --judge <id> --jd-file <file>`. That caches it
     (data/jd_cache/linkedin-<id>.json, which tailor/jd read) and prints the verdict: years, language, red flags, match.
  3. Apply through the normal steps.
  (`--check` still exists to fetch JDs from outside the account, but it costs 1 request per job and draws 429s quickly.)

The search page (/jobs/search-results) drops sortBy and f_E and treats f_TPR only as "past 24 hours", so it can't
find the newest jobs; the logged-out listing honours f_TPR=r<seconds>, sortBy=DD and f_E (experience level).
"""
from __future__ import annotations

import html
import json
import random
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional
from urllib.parse import quote

from .http import UA, HttpError
from .models import Job
from .search import DB_FILE, RESULTS_DIR, ROOT, load_prefs

GUEST = "https://www.linkedin.com/jobs-guest/jobs/api"
VIEW = "https://www.linkedin.com/jobs/view/{}/"
GEO_INDIA = "102713980"
EXPERIENCE = "3,4"             # associate, mid-senior: closest LinkedIn levels to 2-3 years (titles drop senior+)
PAGE = 10                      # results per listing page (fixed by LinkedIn)
MIN_MATCH = 50                 # master resume's ATS score vs the JD; below this the skills overlap is too thin
MAX_REQUESTS = 25              # hard cap per run, listing + detail requests together
PAUSE = (8.0, 15.0)            # seconds between requests (4-8 s still drew 429s from this network)
JD_CACHE = ROOT / "data" / "jd_cache"
STATE = ROOT / "data" / "linkedin_state.json"  # last 429/999, to enforce COOLDOWN_MIN
COOLDOWN_MIN = 45
DEFAULT_KEYWORDS = ["software engineer OR software developer OR SDE OR full stack developer",  # OR keeps requests low
                    "backend developer OR java developer OR python developer OR node.js developer OR devops engineer"]

AGENCY_INDUSTRY = re.compile(r"staffing|recruit|human resources services|outsourcing", re.I)
SCAM_WORDS = re.compile(r"whats ?app|telegram|registration fee|security deposit|(?<!not )(?<!never )pay (?:a |the )?fee|"  # not "will not pay fees to agencies" (New Relic 2026-11-26)
                        r"@(?:gmail|yahoo|outlook|hotmail)\.com|work from home.{0,40}earn|no interview", re.I)
_SUFFIX = re.compile(r"\b(inc|ltd|limited|llc|pvt|private|corp|corporation|co|plc|india|global|technologies|technology|"
                     r"tech|solutions|services|software|systems|group|holdings|the)\b")
def _excluded_companies() -> re.Pattern:
    """data/preferences.json exclude_companies (comma-separated): never applied to via LinkedIn."""
    import json
    p = ROOT / "data" / "preferences.json"
    names = [n.strip().lower() for n in (json.loads(p.read_text()).get("exclude_companies", "") if p.exists() else "").split(",") if n.strip()]
    if "meta" in names:
        names.append("facebook")
    return re.compile(r"\b(" + "|".join(map(re.escape, names)) + r")\b", re.I) if names else re.compile(r"(?!x)x")


BIG_TECH = _excluded_companies()
SENIOR = re.compile(r"\b(senior|sr|lead|principal|staff|manager|architect|director|head)\b", re.I)


class Stopped(Exception):
    """LinkedIn asked us to slow down (429/999), or the per-run request budget is spent."""


class _Client:
    def __init__(self, budget: int = MAX_REQUESTS):
        self.budget, self.used, self.last = budget, 0, 0.0

    def get(self, url: str) -> str:
        if self.used >= self.budget:
            raise Stopped(f"request budget of {self.budget} used up")
        wait = random.uniform(*PAUSE) - (time.time() - self.last)
        if self.last and wait > 0:
            time.sleep(wait)
        self.used += 1
        self.last = time.time()
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})  # no cookies
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (429, 999):
                STATE.write_text(json.dumps({"throttled_at": datetime.now(timezone.utc).isoformat(), "code": e.code}))
                raise Stopped(f"LinkedIn returned {e.code} (slow down); stopping this run")
            raise HttpError(f"GET {url}: {e}")


def _text(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _posted(ago: str, day: str) -> Optional[datetime]:
    """'20 minutes ago' -> datetime; falls back to the card's date (YYYY-MM-DD)."""
    now = datetime.now(timezone.utc)
    m = re.match(r"(\d+)\s+(second|minute|hour|day|week|month)s?\s+ago", ago or "")
    if (ago or "").lower().startswith("just now"):
        return now
    if m:
        n, unit = int(m.group(1)), m.group(2)
        return now - timedelta(**{"weeks" if unit == "week" else "days" if unit == "month" else unit + "s":
                                   n * 30 if unit == "month" else n})
    try:
        return datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _cards(page: str) -> List[Job]:
    jobs = []
    for c in re.findall(r"<li>.*?</li>", page, re.S):
        g = lambda p: (re.search(p, c, re.S) or [None, ""])[1]
        job_id = g(r"jobPosting:(\d+)")
        if not job_id:
            continue
        t = re.search(r'<time[^>]*datetime="([^"]*)"[^>]*>\s*([^<]+)', c)
        jobs.append(Job(source="linkedin", company=_text(g(r'base-search-card__subtitle">.*?>\s*([^<]+)</a>')) or "Unknown",
                        external_id=job_id, title=_text(g(r'base-search-card__title">\s*([^<]+)')),
                        location=_text(g(r'job-search-card__location">\s*([^<]+)')), url=VIEW.format(job_id),
                        posted_at=_posted(t.group(2).strip(), t.group(1)) if t else None))
    return jobs


def details(job_id: str, client: Optional[_Client] = None) -> dict:
    """JD text plus the facts used to judge the post. Cached; the cache file is what tailor/jd read."""
    path = JD_CACHE / f"linkedin-{job_id}.json"
    if path.exists():
        return json.loads(path.read_text())
    page = (client or _Client(budget=1)).get(f"{GUEST}/jobPosting/{job_id}")
    crit = dict((_text(k), _text(v)) for k, v in re.findall(
        r'description__job-criteria-subheader">(.*?)</h3>.*?criteria-text[^>]*>(.*?)</span>', page, re.S))
    d = {"id": job_id,
         "title": _text((re.search(r'top-card-layout__title[^>]*>(.*?)</h', page, re.S) or [None, ""])[1]),
         "company": _text((re.search(r'topcard__org-name-link[^>]*>(.*?)</a>', page, re.S) or [None, ""])[1]),
         "location": _text((re.search(r'topcard__flavor--bullet[^>]*>(.*?)</span>', page, re.S) or [None, ""])[1]),
         "applicants": _text((re.search(r'num-applicants__caption[^>]*>(.*?)</', page, re.S) or [None, ""])[1]),
         "seniority": crit.get("Seniority level", ""), "employment": crit.get("Employment type", ""),
         "industry": crit.get("Industries", ""),
         "jd": _text((re.search(r'show-more-less-html__markup[^>]*>(.*?)</div>', page, re.S) or [None, ""])[1])}
    JD_CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(d, indent=1))
    return d


def judge(job_id: str, jd: str, title: str = "", company: str = "", location: str = "", applicants: str = "",
          industry: str = "") -> dict:
    """Verdict for a JD read on the logged-in job page. Caches it like details(), so tailor/jd work offline."""
    from .fit import language_ok, required_years, seniority_ok
    from .store import Store
    prefs = load_prefs()
    row = Store(DB_FILE).db.execute("SELECT data FROM jobs WHERE uid LIKE ?", (f"linkedin:%:{job_id}",)).fetchone()
    job = Job.from_dict(json.loads(row[0])) if row else Job("linkedin", company or "Unknown", job_id, title, location, VIEW.format(job_id))
    d = {"id": job_id, "title": title or job.title, "company": company or job.company, "location": location or job.location,
         "applicants": applicants, "seniority": "", "employment": "", "industry": industry, "jd": re.sub(r"\s+", " ", jd).strip()}
    JD_CACHE.mkdir(parents=True, exist_ok=True)
    (JD_CACHE / f"linkedin-{job_id}.json").write_text(json.dumps(d, indent=1))
    job.req_years = required_years(d["jd"])
    max_years = prefs.get("max_required_years", 3)
    reasons = ([f"needs {job.req_years}+ years"] if job.req_years and job.req_years > max_years else []) + \
              (["other language/domain"] if not language_ok(d["title"], d["jd"]) else []) + \
              (["VP/AVP/Director corporate title"] if not seniority_ok(d["title"], d["jd"]) else []) + \
              (["big tech (skipped on LinkedIn)"] if BIG_TECH.search(d["company"]) else [])
    kept, low = _rank([(job, "", d)], prefs)
    if not row:  # found by browsing, not by the listing run: store it so tailor/compose/mark know the uid
        Store(DB_FILE).upsert([job])
    if low:
        reasons.append(low[0][1])
    return {"uid": job.uid, "title": d["title"], "company": d["company"], "years": job.req_years,
            "match": d.get("match"), "flags": red_flags(job, d), "skip": reasons, "ok": not reasons}


def jd_text(d: dict) -> str:
    return f"{d['title']}\n{d['location']}\n\n{d['jd']}"


def red_flags(job: Job, d: dict) -> List[str]:
    """Reasons a post looks like an agency, a repost or a scam. Any flag = don't apply without the user's OK."""
    flags = []
    if AGENCY_INDUSTRY.search(d.get("industry", "")):
        flags.append("staffing agency")
    if len(d.get("jd", "")) < 1200:
        flags.append("very short JD")
    if SCAM_WORDS.search(d.get("jd", "")):
        flags.append("scam wording")
    age_h = (datetime.now(timezone.utc) - job.posted_at).total_seconds() / 3600 if job.posted_at else 99
    if "over 200" in d.get("applicants", "").lower() and age_h < 2:
        flags.append("200+ applicants within 2h (repost?)")
    return flags


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", _SUFFIX.sub(" ", name.lower().replace("&", " and ")))


def known_company(name: str) -> bool:
    """True if data/companies.json already watches this employer (fuzzy: 'Amazon Development Centre' ~ 'Amazon')."""
    from .search import COMPANIES_FILE
    n = _norm(name)
    names = [_norm(d["name"]) for d in json.loads(COMPANIES_FILE.read_text())]
    return bool(n) and any(k and (n == k or n.startswith(k) or k.startswith(n)) for k in names)


def find(keywords: List[str], hours: float = 4, pages: int = 2, limit: int = 10, check: bool = False,
         budget: int = MAX_REQUESTS, log=print):
    """Newest-first LinkedIn jobs in India that pass the profile filters. Returns (kept, skipped, requests_used)."""
    from .fit import language_ok, required_years, seniority_ok
    prefs = load_prefs()
    max_years = prefs.get("max_required_years", 3)
    exclude = [w.strip() for w in prefs.get("exclude", "").split(",") if w.strip()]
    bad_title = re.compile(r"\b(" + "|".join(map(re.escape, exclude)) + r")\b", re.I) if exclude else None
    if STATE.exists():  # LinkedIn throttled us recently: wait it out instead of knocking again
        at = datetime.fromisoformat(json.loads(STATE.read_text())["throttled_at"])
        left = COOLDOWN_MIN - (datetime.now(timezone.utc) - at).total_seconds() / 60
        if left > 0:
            log(f"LinkedIn throttled this network {COOLDOWN_MIN - left:.0f} min ago; cooling down {left:.0f} more min. No requests sent.")
            return [], [], 0
    client = _Client(budget)
    seen, found = set(), []
    try:
        for kw in keywords:
            for p in range(pages):
                url = (f"{GUEST}/seeMoreJobPostings/search?keywords={quote(kw)}&geoId={GEO_INDIA}"
                       f"&f_TPR=r{int(hours * 3600)}&sortBy=DD&f_E={quote(EXPERIENCE)}&f_JT=F&start={p * PAGE}")
                cards = _cards(client.get(url))
                found += [j for j in cards if j.external_id not in seen and not seen.add(j.external_id)]
                if len(cards) < PAGE:
                    break
    except Stopped as e:
        log(f"WARNING: {e}")
    found.sort(key=lambda j: j.posted_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    kept, skipped = [], []
    for j in found:
        why = ("big tech (skipped on LinkedIn)" if BIG_TECH.search(j.company) else
               "excluded title" if bad_title and bad_title.search(j.title) else
               "senior title" if SENIOR.search(j.title) else
               "other language in title" if not language_ok(j.title, "") else "")
        (skipped if why else kept).append((j, why, {}))
    if check:  # open each survivor's JD (newest first) until `limit` jobs pass
        checked, unchecked = [], []
        for i, (j, _, _) in enumerate(kept):
            if sum(1 for c in checked if not c[1]) >= limit:
                break
            try:
                d = details(j.external_id, client)
            except Stopped as e:  # keep the rest: their JDs get read on the normal job page in the browser instead
                log(f"WARNING: {e}")
                unchecked = [(u, "", {"unchecked": True}) for u, _, _ in kept[i:]]
                break
            except HttpError as e:
                checked.append((j, f"JD fetch failed: {e}", {}))
                continue
            j.req_years = required_years(d["jd"])
            why = (f"needs {j.req_years}+ years" if j.req_years and j.req_years > max_years else
                   "other language/domain" if not language_ok(j.title, d["jd"]) else
                   "VP/AVP/Director corporate title" if not seniority_ok(j.title, d["jd"]) else
                   "not full-time" if d.get("employment") and "full" not in d["employment"].lower() else "")
            d["flags"] = red_flags(j, d)
            checked.append((j, why, d))
        skipped += [c for c in checked if c[1]]
        kept = [c for c in checked if not c[1]]
        kept, low = _rank(kept, prefs)
        skipped += low
        kept += unchecked[:limit]
    else:  # listing only: rank by location tier, then newest; the JD is judged later from the logged-in job page
        from .search import location_tier
        priority = prefs.get("location_priority") or []
        newest = lambda j: -(j.posted_at.timestamp() if j.posted_at else 0)
        kept.sort(key=lambda c: (location_tier(c[0], priority) if priority else 0, newest(c[0])))
        kept = [(j, why, {"unchecked": True}) for j, why, _ in kept[:limit]]
    from .store import Store
    Store(DB_FILE).upsert([j for j, _, _ in kept])
    return kept, skipped, client.used


def _rank(checked, prefs):
    """Same order as the normal search: location tier (NCR > Bangalore > Pune > Hyderabad > remote), then years fit
    (2+/3+ first, then not stated, then lower), then newest. Adds d["match"] = master resume ATS score vs the JD."""
    from .ats import score
    from .resume import load
    from .search import location_tier
    master = load(ROOT / "resume" / "master.json")
    priority = prefs.get("location_priority") or []
    preferred = prefs.get("preferred_years", [])
    kept, low = [], []
    for j, why, d in checked:
        d["match"] = score(master, jd_text(d), j.title)["overall"]
        (kept if d["match"] >= MIN_MATCH else low).append((j, why or f"low match ({d['match']})", d))
    band = lambda j: 0 if j.req_years in preferred else 1 if j.req_years is None else 2
    newest = lambda j: -(j.posted_at.timestamp() if j.posted_at else 0)
    kept.sort(key=lambda c: (location_tier(c[0], priority) if priority else 0, band(c[0]), newest(c[0])))
    return kept, low


def save(kept, skipped, query: dict):
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / "linkedin_latest.json"  # latest run only; feeds the "Found Jobs" tab of Applications.xlsx
    path.write_text(json.dumps({"query": query,
                                "kept": [{**j.to_dict(), **{k: v for k, v in d.items() if k != "jd"}} for j, _, d in kept],
                                "skipped": [{**j.to_dict(), "reason": why} for j, why, _ in skipped]}, indent=1))
    return path


def main(a):
    if a.judge:
        v = judge(a.judge, Path(a.jd_file).read_text(), a.title or "", a.company or "", a.location or "",
                  a.applicants or "", a.industry or "")
        print(json.dumps(v, indent=1))
        return
    kws = [k.strip() for k in (a.keywords or "").split(",") if k.strip()] or DEFAULT_KEYWORDS
    log = lambda m: print(m, file=sys.stderr)
    kept, skipped, used = find(kws, hours=a.hours, pages=a.pages, limit=a.limit, check=a.check,
                               budget=min(a.budget, MAX_REQUESTS), log=log)
    path = save(kept, skipped, {"keywords": kws, "hours": a.hours, "pages": a.pages})
    now = datetime.now(timezone.utc)
    for j, _, d in kept:
        age = f"{int((now - j.posted_at).total_seconds() // 60)}m" if j.posted_at else "?"
        yrs = "-" if j.req_years is None else f"{j.req_years}+"
        match = f"{d['match']:>3}" if "match" in d else "  -"
        flags = f"  !! {', '.join(d['flags'])}" if d.get("flags") else ""
        if d.get("unchecked"):
            flags += "  UNCHECKED (read the JD on the job page)"
        if not known_company(j.company):
            flags += "  [new company]"
        print(f"{age:>5} | {yrs:>3} | {match} | {j.company[:20]:20} | {j.title[:55]:55} | {j.location[:28]:28} | {j.url} | {j.uid}{flags}")
    if a.verbose:
        for j, why, _ in skipped:
            print(f"  skip: {why:28} | {j.company[:20]:20} | {j.title[:60]}", file=sys.stderr)
    log("columns: age | years asked | match (master resume ATS vs JD) | company | title | location | url | uid")
    log(f"\n{len(kept)} fit, {len(skipped)} skipped | {used} LinkedIn requests (no cookies) | saved {path.name}")
    log("Next: open each job in the logged-in browser as linkedin.com/jobs/view/<id>/ and check the Apply type.")
    if any(not known_company(j.company) for j, _, _ in kept):
        log("[new company]: after clicking Apply, run `python3 -m jobhunt add <external careers URL> --name <Company> "
            "--tags linkedin` so `search` watches its careers page from now on.")
