"""Callback review: are applications getting responses, and if not, what do the silent ones have in common?

`python3 -m jobhunt review` prints days since each application, the response rate per age bucket, channel, city
and ATS score, and says REVIEW DUE when enough applications have aged without callbacks. Each run appends a
snapshot to data/review_history.json so trends across weeks stay visible. Responses are the statuses
interview / offer / rejected (set them with `mark`, or in the Excel Status column).
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime, timezone

from .cleanup import APPLIED_DIR, _slug
from .fit import high_volume
from .search import DB_FILE, ROOT
from .store import Store
from .tracker import found_via, portal_name

HISTORY = ROOT / "data" / "review_history.json"
RESPONDED = ("interview", "offer", "rejected")
AGED_DAYS = 10        # an application this old with no reply counts as "silent"
MIN_AGED = 15         # review once at least this many applications have aged...
MIN_RATE = 0.10       # ...and fewer than this share of them got any response
REVIEW_EVERY_DAYS = 7
def _tiers() -> list:
    """(label, regex) per data/preferences.json location_priority tier."""
    p = ROOT / "data" / "preferences.json"
    pri = json.loads(p.read_text()).get("location_priority", []) if p.exists() else []
    return [(t[0].title(), "|".join(re.escape(x) for x in t)) for t in pri if t] or [("Remote", r"remote")]


TIERS = _tiers()


def _resume_date() -> str:
    """data/preferences.json resume_changed_on (YYYY-MM-DD): compare applications before/after a resume rewrite."""
    p = ROOT / "data" / "preferences.json"
    return (json.loads(p.read_text()).get("resume_changed_on") if p.exists() else "") or "9999-12-31"


RESUME_FIX_DATE = _resume_date()


def _days(applied_at: str) -> int:
    return (datetime.now(timezone.utc) - datetime.fromisoformat(applied_at)).days


def _tier(location: str) -> str:
    return next((name for name, pat in TIERS if re.search(pat, location or "", re.I)), "Other")


def _ats(job: dict) -> str:
    """ATS score bucket of the resume submitted (none for Naukri/Hirist/Instahyre standard profile-resume applies)."""
    from .insights import ats_score
    n = ats_score(job)
    if n is None:
        return "no tailored resume"
    return "90+" if n >= 90 else "80-89" if n >= 80 else "<80"


def _level(title: str) -> str:
    """Seniority the title signals (review 2026-11-26: II/III/Senior titles at product companies reject fastest)."""
    t = title or ""
    if re.search(r"\bsenior\b|\bsr\.?\b", t, re.I):
        return "Senior"
    if re.search(r"\b(III|3)\b", t):
        return "III / 3"
    if re.search(r"\b(II|2)\b|SDE[- ]?2", t):
        return "II / 2"
    return "no level"


def _bucket(d: int) -> str:
    return "0-3 days" if d <= 3 else "4-7 days" if d <= 7 else "8-14 days" if d <= 14 else "15+ days"


def _table(title: str, groups: dict) -> list:
    lines = [f"\n{title}"]
    for key, jobs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        if not jobs:
            continue
        resp = sum(j["status"] in RESPONDED for j in jobs)
        # rejections count as responses, but only tests/interviews/offers are progress (callback review 2026-12-02)
        pos = sum(j["status"] in ("interview", "offer", "assessment") for j in jobs)
        lines.append(f"  {key:22} {len(jobs):4} applied  {resp:3} responses  ({resp / len(jobs):.0%})"
                     f"  {pos:2} positive  {resp - sum(j['status'] in ('interview', 'offer') for j in jobs):3} rejected")
    return lines


def run() -> str:
    apps = [a for a in Store(DB_FILE).applications() if a.get("applied_at")]
    for a in apps:
        a["days"] = _days(a["applied_at"])
    aged = [a for a in apps if a["days"] >= AGED_DAYS]
    aged_resp = sum(a["status"] in RESPONDED for a in aged)
    rate = aged_resp / len(aged) if aged else 0.0
    history = json.loads(HISTORY.read_text()) if HISTORY.exists() else []
    # time since the last run that flagged a review (or the first run ever), not since any run
    last = next((h["date"] for h in reversed(history) if h.get("due")), history[0]["date"] if history else None)
    since_last = (datetime.now(timezone.utc) - datetime.fromisoformat(last)).days if last else None

    out = [f"{len(apps)} applications, oldest {max((a['days'] for a in apps), default=0)} days ago; "
           f"{sum(a['status'] in RESPONDED for a in apps)} responses so far; "
           f"{sum(a['status'] == 'assessment' for a in apps)} tests/assignments pending."]
    for name, key in (("By age", lambda a: _bucket(a["days"])), ("By channel", lambda a: f"{found_via(a)} / {portal_name(a)}"),
                      ("By city", lambda a: _tier(a["location"])), ("By ATS score", _ats),
                      ("By title level", lambda a: _level(a["title"])),
                      ("By company type", lambda a: "Large MNC/bank" if high_volume(a["company"]) else "Other")):
        groups = defaultdict(list)
        for a in apps:
            groups[key(a)].append(a)
        out += _table(name, groups)
    rej = [a for a in apps if a["status"] == "rejected"]
    if rej:
        by_co = defaultdict(int)
        for a in rej:
            by_co[a["company"]] += 1
        out.append(f"\nRejections: {len(rej)}. Companies with 2+: "
                   + (", ".join(f"{c} {n}" for c, n in sorted(by_co.items(), key=lambda kv: -kv[1]) if n >= 2) or "none"))
    from .insights import build as build_insights
    ins = build_insights(apps)
    out.append("\nPositive responses (tests/interviews) by channel + resume  [data/response_insights.json]:")
    out += [f"  {r['group']:45} {r['applied']:4} applied  {r['positive']:2} positive  {r['rejected']:2} rejected"
            f"  avg ATS {r['avg_ats'] or '-'}" for r in ins["by_channel_and_resume"]]
    # new standard resume (user, 2026-12-04; "keep an eye on applications after this resume fix", 2026-12-07)
    new = [a for a in apps if a["applied_at"][:10] >= RESUME_FIX_DATE]
    old = [a for a in apps if a["applied_at"][:10] < RESUME_FIX_DATE]
    if new:
        out += _table(f"New resume cohort (applied since {RESUME_FIX_DATE}) vs before", {"since " + RESUME_FIX_DATE: new, "before": old})
        nrej = [a for a in new if a["status"] == "rejected"]
        out.append(f"  New-cohort rejections ({len(nrej)}; study each JD vs resume):")
        out += [f"    {a['company']} - {a['title']} ({found_via(a)}, {a['days']}d)" for a in nrej] or ["    none"]
    pending = [a for a in apps if a["status"] == "assessment"]
    if pending:
        out.append("\nTests/assignments waiting for the user:")
        out += [f"  {a['company']} - {a['title']} ({a['days']}d): {a['action']}" for a in pending]

    due = (len(aged) >= MIN_AGED and rate < MIN_RATE) or (since_last is not None and since_last >= REVIEW_EVERY_DAYS and aged)
    if due:
        out.append(f"\nREVIEW DUE: {len(aged)} applications are {AGED_DAYS}+ days old with {aged_resp} responses ({rate:.0%}).")
        out.append("  1. Search Gmail (read-only) for replies from these companies and mark interview/rejected/assessment.")
        out.append("  2. Compare the tables above: which channel, city, ATS band or seniority gets replies, which never does.")
        out.append("  3. Write the findings and the changes to make into IMPROVEMENTS.md under 'Callback review <date>'.")
    else:
        out.append(f"\nNo review due ({len(aged)} applications are {AGED_DAYS}+ days old; "
                   f"review at {MIN_AGED}+ with under {MIN_RATE:.0%} responses, or every {REVIEW_EVERY_DAYS} days).")
    history.append({"date": datetime.now(timezone.utc).isoformat(), "applications": len(apps), "aged": len(aged),
                    "aged_responses": aged_resp, "responses": sum(a["status"] in RESPONDED for a in apps), "due": bool(due)})
    HISTORY.write_text(json.dumps(history[-200:], indent=2))
    return "\n".join(out)
