"""The user's profile, in one place, for every script that fills a form.

Personal values (name, email, phone, city, salary, work history, links) live ONLY in gitignored files:
  data/answers.json   form answers (personal, work, education, eligibility, eeo)
  resume/master.json  the resume (experience, projects, education, links)
`me()` merges them into one flat dict; `python3 -m jobhunt build` writes it to data/me.json and injects it into the
generated browser scripts (*.gen.js), so no committed source file ever contains a personal value.

Browser sources read the profile through the marker  /*ME*/null/*ME*/  (replaced by the JSON at build time), or via the
global ME that research/pw.js defines from data/me.json for every script it runs.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANSWERS = ROOT / "data" / "answers.json"
MASTER = ROOT / "resume" / "master.json"
ME_FILE = ROOT / "data" / "me.json"
RULES_FILE = ROOT / "data" / "resume_rules.json"
MARKER = re.compile(r"/\*ME\*/.*?/\*ME\*/", re.S)


def _load(p: Path) -> dict:
    return json.loads(p.read_text()) if p.exists() else {}


def me() -> dict:
    a, m = _load(ANSWERS), _load(MASTER)
    pe, w, ed = a.get("personal", {}), a.get("work", {}), a.get("education", {})
    links = {l.get("label", "").lower(): l.get("url", "") for l in m.get("contact", {}).get("links", [])}
    phone = str(pe.get("phone") or "")
    jobs = [{"company": e.get("company", ""), "title": e.get("title", ""), "start": e.get("start", ""),
             "end": e.get("end", ""), "location": e.get("location", ""),
             "start_mmyyyy": _mmyyyy(e.get("start", "")), "end_mmyyyy": _mmyyyy(e.get("end", "")),
             "current": str(e.get("end", "")).lower() in ("present", "current", "now", "")} for e in m.get("experience", [])]
    perm = [x.strip() for x in str(pe.get("permanent_address") or "").split(",")]
    exp_rule = w.get("expected_ctc_rule") or {}
    return {
        "name": m.get("name") or f"{pe.get('first_name', '')} {pe.get('last_name', '')}".strip(),
        "first_name": pe.get("first_name", ""), "last_name": pe.get("last_name", ""),
        "email": pe.get("email") or m.get("contact", {}).get("email", ""),
        "phone": phone, "phone_code": str(pe.get("phone_country_code") or ""),
        "city": pe.get("current_city", ""), "state": pe.get("state", ""), "country": pe.get("country", ""),
        "address": pe.get("address_line") or "", "postal_code": str(pe.get("postal_code") or ""),
        "linkedin": pe.get("linkedin") or links.get("linkedin", ""),
        "github": pe.get("github") or links.get("github", ""),
        "portfolio": pe.get("portfolio") or links.get("portfolio", "") or links.get("coding profile", ""),
        "coding_profile": links.get("coding profile", ""),
        "links": [l.get("url", "") for l in m.get("contact", {}).get("links", [])],
        "years": w.get("total_experience_years", ""),
        "current_company": w.get("current_company", ""), "current_title": w.get("current_title", ""),
        "current_ctc": w.get("current_ctc_lpa", ""), "expected_ctc": w.get("expected_ctc_lpa", ""),
        "expected_ctc_big": w.get("expected_ctc_big_lpa") or (exp_rule.get("big_tech") if isinstance(exp_rule, dict) else ""),
        "salary_unit": a.get("salary_unit", "LPA"),
        "notice_days": w.get("notice_period_days", 0),
        "product_company": w.get("product_company", True),
        "relocate": w.get("willing_to_relocate", True),
        "onsite_ok": w.get("open_to_hybrid_onsite", True),
        # answers.json screening + eligibility, used by the browser scripts (never hardcode these in a script)
        "screening_style": (a.get("screening") or {}).get("style", "pass"),
        "min_skill_years": (a.get("screening") or {}).get("min_skill_years") or w.get("total_experience_years") or 1,
        "authorized": (a.get("eligibility") or {}).get("authorized_to_work_in_india", (a.get("eligibility") or {}).get("authorized_to_work", True)),
        "needs_sponsorship": (a.get("eligibility") or {}).get("requires_visa_sponsorship", False),
        "holds_passport": (a.get("eligibility") or {}).get("holds_passport", True),
        "nationality": pe.get("nationality", ""),
        "gender": pe.get("gender", ""), "pronouns": pe.get("pronouns", ""),
        "eeo": a.get("eeo", {}),
        "field_avoid": ed.get("field_of_study_avoid", ""),
        "field_search": ed.get("field_of_study_search") or [x for x in (ed.get("major", ""), "Computer Science") if x],
        "preferred_locations": w.get("preferred_locations", []),
        "degree": ed.get("degree", ""), "major": ed.get("major", ""), "school": ed.get("school", ""),
        "grad_year": str(ed.get("graduation_year") or ""),
        "edu_start_year": str(ed.get("start") or "")[:4], "edu_end_year": str(ed.get("end") or "")[:4],
        "grade": str(ed.get("cgpa") or ed.get("percentage") or ""),
        "perm_address": pe.get("permanent_address") or "", "perm_line1": perm[0] if perm else "",
        "perm_city": perm[1] if len(perm) > 1 else "", "perm_state": perm[2] if len(perm) > 2 else "",
        "perm_postal": str(pe.get("permanent_postal_code") or ""),
        "current_address": pe.get("current_address") or "",
        "dob": str(pe.get("date_of_birth") or ""), "dob_mmddyyyy": _dob(pe.get("date_of_birth"), "%m%d%Y"),
        "title_fixes": a.get("title_fixes", {}),
        "jobs": jobs,
        "employers": [j["company"] for j in jobs],
        "projects": [p.get("name", "") for p in m.get("projects", [])],
        "project_urls": [p.get("url", "") for p in m.get("projects", [])],
    }


_MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}


def _mmyyyy(d: str) -> str:
    """'May 2026' / '2026-05' -> '052026' (Workday date inputs); '' when not a date."""
    d = str(d or "").strip()
    m = re.match(r"([A-Za-z]{3})[a-z]*\.?\s+(\d{4})", d)
    if m and m.group(1).lower() in _MONTHS:
        return f"{_MONTHS[m.group(1).lower()]:02d}{m.group(2)}"
    m = re.match(r"(\d{4})-(\d{1,2})", d)
    return f"{int(m.group(2)):02d}{m.group(1)}" if m else ""


def _dob(d, fmt: str) -> str:
    from datetime import datetime
    try:
        return datetime.strptime(str(d), "%Y-%m-%d").strftime(fmt)
    except (TypeError, ValueError):
        return ""


def resume_rules() -> dict:
    """data/resume_rules.json with defaults derived from master.json (see templates/resume_rules.example.json)."""
    m, r = _load(MASTER), _load(RULES_FILE)
    out = {"exp_bullets": 5, "proj_bullets": 3, "projects": [p.get("name", "") for p in m.get("projects", [])][:1],
           "lead_verbs": {}, "cutover": {}, "exp_metrics": 4, "proj_metrics": 3, "max_unbacked": 4}
    out.update({k: v for k, v in r.items() if not k.startswith("_")})
    return out


REPO_MARKER = re.compile(r"/\*REPO\*/.*?/\*REPO\*/", re.S)


def inject(js: str, data: dict | None = None) -> str:
    """Replace every /*ME*/../*ME*/ marker with the profile JSON and /*REPO*/../*REPO*/ with the repo path."""
    blob = json.dumps(data if data is not None else me(), ensure_ascii=False)
    js = MARKER.sub(lambda _: f"/*ME*/{blob}/*ME*/", js)
    return REPO_MARKER.sub(lambda _: f"/*REPO*/{json.dumps(str(ROOT))}/*REPO*/", js)


def write_me() -> Path:
    ME_FILE.write_text(json.dumps(me(), indent=1, ensure_ascii=False))
    return ME_FILE


def private_strings() -> list[str]:
    """Values that must never appear in a committed file (used by the privacy check)."""
    d, a = me(), _load(ANSWERS)
    vals = {d["name"], d["first_name"] + " " + d["last_name"], d["email"], d["phone"], d["address"], d["postal_code"],
            d["linkedin"], d["github"], d["portfolio"], d["coding_profile"], d["school"]}
    vals |= set(d["links"]) | set(d["project_urls"])
    pe = a.get("personal", {})
    vals |= {str(pe.get("date_of_birth") or ""), d["perm_line1"], d["perm_postal"], d["perm_address"], d["perm_city"], d["dob_mmddyyyy"],
             _dob(pe.get("date_of_birth"), "%d/%m/%Y"), _dob(pe.get("date_of_birth"), "%d%m%Y"), _dob(pe.get("date_of_birth"), "%m/%d/%Y")}
    for k in ("still_needed",):
        for v in (a.get(k) or {}).values():
            if isinstance(v, str) and not v.startswith("_"):
                vals.add(v)
    if d["email"]:
        vals.add(d["email"].split("@")[0])
    gh = d["github"].rstrip("/").rsplit("/", 1)[-1] if d["github"] else ""
    if gh:
        vals.add(gh)
    digits = re.sub(r"\D", "", d["phone"])
    if len(digits) >= 8:
        vals.add(digits[-10:])
    extra = ROOT / "data" / "private_terms.txt"   # optional: old addresses, family names... one per line
    if extra.exists():
        vals |= {l.strip() for l in extra.read_text().splitlines() if l.strip() and not l.startswith("#")}
    return sorted(v for v in vals if v and len(v) >= 5)
