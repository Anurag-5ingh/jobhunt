"""Applications.xlsx, rebuilt from data/jobs.db. Tabs:
  Applications   one row per job applied to
  Action Needed  what only the user can do: tests (jobs marked assessment) + data/action_needed.json
  Found Jobs     the latest search / LinkedIn results not yet applied to or skipped (results/*latest.json)
  Insights       response rate by channel and by resume used (tailored + ATS score vs standard profile resume)

Status and Notes edited in Excel are synced back into the DB before each rebuild, so the
spreadsheet and the DB never disagree.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from . import insights, xlsx
from .search import COMPANIES_FILE, DB_FILE, RESULTS_DIR, ROOT
from .store import APPLIED_STAGES, Store

TRACKER_FILE = ROOT / "Applications.xlsx"
HEADERS = ["Applied On", "Days", "Company", "Role", "Location", "Portal", "Found Via", "Job Description", "Resume",
           "Application Status", "Status", "Resume Used", "ATS", "Action Needed", "Action Link", "Notes", "ID"]
WIDTHS = [12, 6, 20, 45, 24, 13, 13, 12, 12, 26, 11, 22, 6, 45, 14, 40, 34]
STATUS_COL = HEADERS.index("Status")
ACTIONS_FILE = ROOT / "data" / "action_needed.json"
ACTION_HEADERS = ["Priority", "Type", "What to do", "Link", "Details", "Added"]
ACTION_WIDTHS = [8, 15, 50, 14, 110, 11]
# Outreach tab (user 2026-12-20): hiring posts with an email/DM contact, from data/outreach.json (research/outreach_filter.py)
OUTREACH_HEADERS = ["Found", "Company", "Hiring person", "Email", "DM?", "Role", "Tech", "Years", "Source", "Source link", "Status", "Notes"]
OUTREACH_WIDTHS = [11, 24, 30, 36, 6, 45, 40, 7, 14, 12, 10, 60]
# Cold Emails tab (user 2026-12-20): every cold email/DM planned or sent, from data/cold_emails.json (template: data/outreach_template.md)
COLD_HEADERS = ["Company", "To (name)", "Email / DM", "Role", "Tech", "Source", "Source link", "Opener", "Resume", "Status",
                "Sent on", "Follow-up due", "Follow-up sent", "Reply", "Notes"]
COLD_WIDTHS = [22, 22, 36, 40, 36, 14, 10, 8, 10, 12, 11, 13, 13, 30, 50]
FOUND_HEADERS = ["Posted", "Company", "Role", "Location", "Job Link", "Found By", "Years Asked", "Status", "ID"]
FOUND_WIDTHS = [11, 22, 50, 28, 11, 10, 11, 10, 40]


PORTALS = [("myworkdayjobs", "Workday"), ("oraclecloud", "Oracle"), ("smartrecruiters", "SmartRecruiters"),
           ("greenhouse", "Greenhouse"), ("lever.co", "Lever"), ("ashbyhq", "Ashby"), ("workable", "Workable"),
           ("amazon.jobs", "Amazon"), ("linkedin.com", "LinkedIn Easy Apply"), ("eightfold", "Eightfold")]


def portal_name(job: dict) -> str:
    """The site the application was submitted on. LinkedIn finds can end on any portal; its status URL tells which."""
    if job["source"] != "linkedin":
        return job["source"].title()
    url = (job.get("status_url") or "").lower()
    return next((name for key, name in PORTALS if key in url), "Company site")


def found_via(job: dict) -> str:
    return insights.channel(job)


def status_link(job: dict, companies: dict) -> xlsx.Link:
    """Where the candidate can check this application's status."""
    if job.get("status_url"):
        return xlsx.Link(job["status_url"], "Check status")
    cfg = companies.get((job["company"], job["source"]), {})
    src = job["source"]
    if src == "workday" and cfg:
        return xlsx.Link(f"https://{cfg['host']}/{cfg['site']}/userHome", "My applications (Workday)")
    if src == "oracle" and cfg:
        return xlsx.Link(f"https://{cfg['host']}/hcmUI/CandidateExperience/en/sites/{cfg['site']}/my-profile",
                         "My applications (Oracle)")
    if src == "smartrecruiters":
        return xlsx.Link("https://my.smartrecruiters.com/", "My applications (SR)")
    if src == "greenhouse":
        return xlsx.Link("https://my.greenhouse.io/", "MyGreenhouse")
    # Lever / Ashby / Workable have no candidate portal; updates arrive by email.
    q = quote(f'"{job["company"]}" (application OR applying OR interview)')
    return xlsx.Link(f"https://mail.google.com/mail/u/0/#search/{q}", "Status emails (Gmail)")


def sync_from_excel(store: Store) -> int:
    """Pull Status/Notes the user edited in Excel back into the DB. Returns rows changed."""
    if not TRACKER_FILE.exists():
        return 0
    changed = 0
    try:
        rows = xlsx.read_rows(TRACKER_FILE)[1:]
    except Exception:
        return 0  # unreadable (e.g. open mid-save); the DB stays the source of truth
    if not rows:
        return 0
    head = xlsx.read_rows(TRACKER_FILE)[0]  # look columns up by name so older layouts still sync
    if not {"ID", "Status", "Notes"} <= set(head):
        return 0
    i_id, i_status, i_notes = head.index("ID"), head.index("Status"), head.index("Notes")
    current = {a["uid"]: a for a in store.applications()}
    for row in rows:
        row = row + [""] * (len(head) - len(row))
        uid, status, notes = row[i_id], row[i_status].strip().lower(), row[i_notes]
        a = current.get(uid)
        if not a or (status == a["status"] and notes == (a["notes"] or "")):
            continue
        if status in APPLIED_STAGES or status in ("new", "shortlisted", "skipped"):
            store.db.execute("UPDATE jobs SET status=?, notes=? WHERE uid=?", (status, notes, uid))
            changed += 1
    store.db.commit()
    return changed


def _split_action(action: str) -> tuple:
    """'<url> | <steps>' -> (url, steps). Either part may be missing."""
    url = next((w for w in action.split() if w.startswith("http")), "")
    steps = action.replace(url, "").strip(" |")
    return url, steps


def _resume_link(job: dict):
    from .cleanup import resume_pdf
    pdf = resume_pdf(job)
    return xlsx.Link(pdf.as_uri(), "Open PDF") if pdf else ""


def build(sync: bool = True) -> tuple:
    """sync=False when the caller already synced and then changed the DB (mark): a second sync would undo it."""
    store = Store(DB_FILE)
    synced = sync_from_excel(store) if sync else 0
    companies = {(d["name"], d["source"]): d for d in json.loads(COMPANIES_FILE.read_text())}
    rows = []
    for a in store.applications():
        applied = a["applied_at"][:10] if a.get("applied_at") else ""
        days = (datetime.now().date() - datetime.fromisoformat(applied).date()).days if applied else ""
        url, steps = _split_action(a.get("action") or "")
        score = insights.ats_score(a)
        rows.append([applied, days, a["company"], a["title"], a["location"], portal_name(a), found_via(a),
                     xlsx.Link(a["url"], "View JD"), _resume_link(a), status_link(a, companies), a["status"],
                     insights.resume_kind(a, score), score if score is not None else "", steps, xlsx.Link(url, "Open test") if url else "", a["notes"] or "", a["uid"]])
    xlsx.write_book(TRACKER_FILE, [
        {"name": "Applications", "headers": HEADERS, "rows": rows, "widths": WIDTHS,
         "dropdowns": {STATUS_COL: list(APPLIED_STAGES)}},
        {"name": "Action Needed", "headers": ACTION_HEADERS, "rows": _action_rows(store), "widths": ACTION_WIDTHS},
        {"name": "Cold Emails", "headers": COLD_HEADERS, "rows": _cold_rows(), "widths": COLD_WIDTHS},
        {"name": "Outreach", "headers": OUTREACH_HEADERS, "rows": _outreach_rows(), "widths": OUTREACH_WIDTHS},
        {"name": "Found Jobs", "headers": FOUND_HEADERS, "rows": _found_rows(store), "widths": FOUND_WIDTHS},
        {"name": "Insights", "headers": insights.SHEET_HEADERS, "rows": insights.sheet_rows(insights.build(store.applications())),
         "widths": insights.SHEET_WIDTHS}])
    return TRACKER_FILE, len(rows), synced


def _outreach_rows() -> list:
    import json
    from pathlib import Path
    p = Path(__file__).resolve().parents[1] / "data" / "outreach.json"
    if not p.exists():
        return []
    rows = []
    for l in json.loads(p.read_text()):
        if l.get("status") == "rejected":
            continue
        who = l.get("person", "") + (" (" + l["person_title"][:40] + ")" if l.get("person_title") else "")
        rows.append([l.get("found", ""), l.get("company", ""), who, ", ".join(l.get("emails", [])), "Yes" if l.get("dm_ok") else "",
                     l.get("role", ""), ", ".join(l.get("tech", [])), l.get("years", ""), l.get("source", ""),
                     _link(l.get("link", ""), "Open"), l.get("status", ""), l.get("note", "")])
    return sorted(rows, key=lambda r: r[0], reverse=True)


def _cold_rows() -> list:
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    p = root / "data" / "cold_emails.json"
    if not p.exists():
        return []
    rows = []
    for c in json.loads(p.read_text()):
        pdf = c.get("resume", "")
        rows.append([c.get("company", ""), c.get("to_name", ""), c.get("to", ""), c.get("role", ""), ", ".join(c.get("tech", [])),
                     c.get("source", ""), _link(c.get("link", ""), "Open"), c.get("opener", ""),
                     _link(str(root / pdf) if pdf else "", "PDF"), c.get("status", ""), c.get("sent", ""),
                     c.get("followup_due", ""), c.get("followup_sent", ""), c.get("reply", ""), c.get("notes", "")])
    return rows


def _link(url: str, text: str):
    return xlsx.Link(url, text) if url else ""


def _action_rows(store: Store) -> list:
    rows = []
    for a in store.applications():
        if a["status"] == "assessment":
            url, steps = _split_action(a.get("action") or "")
            rows.append([1, "Test", f"{a['company']} - {a['title']}", _link(url, "Open test"), steps,
                         (a.get("applied_at") or "")[:10]])
    items = json.loads(ACTIONS_FILE.read_text()).get("items", []) if ACTIONS_FILE.exists() else []
    rows += [[i.get("priority", 5), i.get("type", ""), i.get("what", ""), _link(i.get("link", ""), "Open"),
              i.get("details", ""), i.get("added", "")] for i in items]
    return sorted(rows, key=lambda r: r[0])


def _found_rows(store: Store) -> list:
    """Jobs from the latest search and LinkedIn run that are still open (not applied/skipped)."""
    jobs = []
    for name, by in (("latest.json", "search"), ("linkedin_latest.json", "LinkedIn")):
        f = RESULTS_DIR / name
        if f.exists():
            d = json.loads(f.read_text())
            jobs += [(j, by) for j in d.get("jobs", d.get("kept", []))]
    rows, seen = [], set()
    for j, by in jobs:
        uid = j.get("uid") or ""
        status = store.status_of(uid) if uid else None
        if uid in seen or status not in (None, "new"):
            continue
        seen.add(uid)
        rows.append([(j.get("posted_at") or "")[:10], j.get("company", ""), j.get("title", ""), j.get("location", ""),
                     _link(j.get("url", ""), "Open job"), by, j.get("req_years") or "", status or "new", uid])
    return rows
