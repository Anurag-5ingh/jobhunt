"""Which channel and which resume get responses: one record per application, kept in data/response_insights.json.

For every application: where it was found (LinkedIn, Naukri, Hirist, career page...), the portal it was submitted on,
the resume used (tailored PDF + its ATS score, or the platform's standard profile resume) and the outcome.
Positive = assessment / interview / offer; rejected counts as a response but not a positive one.
Rebuilt on every tracker rebuild (the Insights tab of Applications.xlsx) and by `jobhunt review`, so the numbers
always match the DB. Read it before choosing where to apply next: put the volume where positives come from.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime, timezone

from .cleanup import APPLIED_DIR, _slug, _uid_of
from .search import ROOT

INSIGHTS_FILE = ROOT / "data" / "response_insights.json"
POSITIVE = ("assessment", "interview", "offer")
SOURCES = {"linkedin": "LinkedIn", "naukri": "Naukri", "hirist": "Hirist", "instahyre": "Instahyre",
           "wellfound": "Wellfound", "cutshort": "Cutshort"}


def channel(job: dict) -> str:
    return SOURCES.get(job.get("source", ""), "Career page")


def archive_dir(job: dict):
    base = APPLIED_DIR / job["company"].replace("/", "-")
    d = base / _slug(job.get("title", ""))
    if job.get("uid") and base.exists():
        d = next((x for x in sorted(base.glob(d.name + "*")) if _uid_of(x) == job["uid"]), d)
    return d if d.exists() else None


def ats_score(job: dict):
    d = archive_dir(job)
    rep = d / "report.txt" if d else None
    m = re.search(r"ATS score: (\d+)", rep.read_text()) if rep and rep.exists() else None
    return int(m.group(1)) if m else None


def resume_kind(job: dict, score) -> str:
    if score is not None:
        return "Tailored 90+" if score >= 90 else "Tailored 80-89" if score >= 80 else "Tailored <80"
    return "Standard profile resume"


def records(apps: list) -> list:
    out = []
    for a in apps:
        score = ats_score(a)
        out.append({"uid": a["uid"], "company": a["company"], "title": a["title"], "applied": (a.get("applied_at") or "")[:10],
                    "channel": channel(a), "resume": resume_kind(a, score), "ats": score, "status": a["status"]})
    return out


def summarize(recs: list, key) -> list:
    g = defaultdict(list)
    for r in recs:
        g[key(r)].append(r)
    rows = []
    for k, rs in g.items():
        pos = sum(r["status"] in POSITIVE for r in rs)
        rej = sum(r["status"] == "rejected" for r in rs)
        scores = [r["ats"] for r in rs if r["ats"] is not None]
        rows.append({"group": k, "applied": len(rs), "positive": pos, "rejected": rej,
                     "positive_rate": round(pos / len(rs), 3), "avg_ats": round(sum(scores) / len(scores)) if scores else None,
                     "positives": [f"{r['company']} ({r['status']})" for r in rs if r["status"] in POSITIVE]})
    return sorted(rows, key=lambda r: (-r["positive_rate"], -r["applied"]))


def build(apps: list) -> dict:
    recs = records(apps)
    data = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "by_channel": summarize(recs, lambda r: r["channel"]),
            "by_resume": summarize(recs, lambda r: r["resume"]),
            "by_channel_and_resume": summarize(recs, lambda r: f"{r['channel']} + {r['resume']}"),
            "applications": recs}
    INSIGHTS_FILE.write_text(json.dumps(data, indent=1))
    return data


def sheet_rows(data: dict) -> list:
    rows = []
    for name in ("by_channel", "by_resume", "by_channel_and_resume"):
        for r in data[name]:
            rows.append([name.replace("by_", "").replace("_", " "), r["group"], r["applied"], r["positive"], r["rejected"],
                         f"{r['positive_rate']:.0%}", r["avg_ats"] or "", ", ".join(r["positives"])])
    return rows


SHEET_HEADERS = ["View", "Group", "Applied", "Tests/Interviews", "Rejected", "Positive Rate", "Avg ATS", "Positive From"]
SHEET_WIDTHS = [18, 45, 9, 15, 9, 12, 9, 80]
