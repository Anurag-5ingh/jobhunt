"""Per-job workspace: fetch the JD, copy the master resume, score, render.

Folder layout: resume/tailored/<company>-<title-slug>/
  job.json      job metadata (uid, url, company, title)
  jd.txt        full job description
  resume.json   tailored copy of resume/master.json (edit this)
  report.txt    latest ATS report
  <Name>_Resume.pdf
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from .ats import format_report, score
from .models import Company
from .resume import load, to_pdf
from .search import COMPANIES_FILE, DB_FILE, ROOT
from .sources import REGISTRY
from .store import Store

MASTER = ROOT / "resume" / "master.json"
TAILORED_DIR = ROOT / "resume" / "tailored"


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]


def _company_cfg(name: str, source: str) -> dict:
    for d in json.loads(COMPANIES_FILE.read_text()):
        if d["name"] == name and d["source"] == source:
            return d
    raise LookupError(f"{name} ({source}) not in companies.json")


def resolve(ref: str):
    """ref = job uid from search results, or a job posting URL. Returns (Company, job_id, url, meta)."""
    row = Store(DB_FILE).db.execute("SELECT data FROM jobs WHERE uid=?", (ref,)).fetchone()
    if row:
        j = json.loads(row[0])
        if j["source"] == "linkedin":  # found by `jobhunt linkedin`, not a companies.json board
            return Company(name=j["company"], source="linkedin", config={}), j["external_id"], j["url"], j
        return Company.from_dict(dict(_company_cfg(j["company"], j["source"]))), j["external_id"], j["url"], j
    for cls in REGISTRY.values():
        cfg = cls.job_from_url(ref)
        if cfg:
            job_id = cfg.pop("id")
            name = cfg.get("tenant") or cfg.get("token") or cfg.get("host", "").split(".")[0]
            if cls.name == "linkedin":
                from .linkedin import VIEW, details
                d = details(job_id)
                meta = {"uid": None, "url": VIEW.format(job_id), "company": d["company"] or "LinkedIn",
                        "source": "linkedin", "title": d["title"], "external_id": job_id}
                return Company(name=meta["company"], source="linkedin", config={}), job_id, meta["url"], meta
            meta = {"uid": None, "url": ref, "company": name, "source": cls.name, "title": ""}
            return Company(name=name, source=cls.name, config=cfg), job_id, ref, meta
    raise LookupError(f"not a known job uid or supported job URL: {ref}")


def fetch_jd(ref: str):
    company, job_id, url, meta = resolve(ref)
    text = REGISTRY[company.source]().describe(company, job_id, url)
    if not meta.get("title"):
        meta["title"] = text.strip().splitlines()[0] if text.strip() else job_id
    return text, meta


def _register(meta: dict, ref: str) -> None:
    """A job opened by URL (Naukri 'Apply on company site', LinkedIn external Apply) has no DB row: add one, so `mark`,
    the tracker and the archive work (TSYS 2026-11-26 came back with uid null)."""
    from .sources.base import Job
    name = meta.get("company") or "Unknown"
    try:  # use the companies.json display name when the board is watched
        cfgs = json.loads((ROOT / "data" / "companies.json").read_text())
        name = next((c["name"] for c in cfgs if c.get("source") == meta.get("source") and name.lower() in
                     (c.get("tenant", "").lower(), c.get("token", "").lower(), c.get("name", "").lower())), name)
    except (OSError, ValueError):
        pass
    if name.islower():
        name = name.upper() if len(name) <= 4 else name.title()
    job_id = str(meta.get("external_id") or ref.rstrip("/").split("/")[-1].split("_")[-1])
    job = Job(meta["source"], name, job_id, meta.get("title", ""), meta.get("location", ""), meta.get("url") or ref)
    Store(DB_FILE).upsert([job])
    meta.update(uid=job.uid, company=name, external_id=job_id)


def create_custom(url: str, jd: str, company: str, title: str, location: str = "") -> Path:
    """Workspace for a job on a custom careers site no adapter covers (Snap2insight 2026-11-26): the caller passes the
    JD text read from the page. Registers a DB row (source "custom") so mark/tracker/archive work."""
    if not (company and title):
        raise SystemExit("--jd-file needs --company and --title")
    from .sources.base import Job
    job_id = slug(url.rstrip("/").split("/")[-1])[:60] or slug(title)
    job = Job("custom", company, job_id, title, location, url)
    Store(DB_FILE).upsert([job])
    meta = {"uid": job.uid, "company": company, "title": title, "location": location, "url": url,
            "source": "custom", "external_id": job_id}
    d = TAILORED_DIR / slug(f"{company}-{title}")
    d.mkdir(parents=True, exist_ok=True)
    (d / "job.json").write_text(json.dumps(meta, indent=2))
    (d / "jd.txt").write_text(f"# {company} | {title} | {url}\n\n{jd}")
    if not (d / "resume.json").exists():
        shutil.copy(MASTER, d / "resume.json")
    return d


def create(ref: str) -> Path:
    jd, meta = fetch_jd(ref)
    if not meta.get("uid") and meta.get("source"):
        _register(meta, ref)
    d = TAILORED_DIR / slug(f"{meta['company']}-{meta['title']}")
    if (d / "job.json").exists() and json.loads((d / "job.json").read_text()).get("uid") != meta.get("uid"):
        d = d.with_name(d.name + "-" + slug(str(meta.get("external_id") or meta.get("uid") or "2")))  # same title, other job
    d.mkdir(parents=True, exist_ok=True)
    (d / "job.json").write_text(json.dumps(meta, indent=2))
    (d / "jd.txt").write_text(jd)
    if not (d / "resume.json").exists():
        shutil.copy(MASTER, d / "resume.json")
    return d


def report(d: Path) -> str:
    """Score the rendered PDF (what the ATS parses) when it is up to date; otherwise resume.json."""
    meta = json.loads((d / "job.json").read_text())
    r = load(d / "resume.json")
    pdf = d / f"{r['name'].replace(' ', '_')}_Resume.pdf"
    text, checks, note = None, None, ""
    if pdf.exists():
        if pdf.stat().st_mtime >= (d / "resume.json").stat().st_mtime:
            from .ats import parse_checks
            from .pdftext import extract
            data = extract(pdf)
            text, checks = data["text"], parse_checks(data, r)
        else:
            note = "\n(resume.json changed after the PDF; run render to score the PDF)"
    rep = score(r, (d / "jd.txt").read_text(), meta.get("title", ""), text=text)
    txt = format_report(rep, checks) + note
    if (d / "rules.txt").exists() and not note:
        txt += "\n" + (d / "rules.txt").read_text().rstrip()
    (d / "report.txt").write_text(txt + "\n")
    (d / "report.json").write_text(json.dumps(rep, indent=2))
    return txt


def pin_static(r: dict) -> bool:
    """User rule (2026-11-21): the header (name, contact links, phone) and every job's company, title, dates and location,
    plus education, are static and always come from master.json. Tailoring changes only bullets and skills.
    Puts the master values back into r; returns True when r had drifted."""
    m = load(MASTER)
    before = json.dumps(r, sort_keys=True)
    r["name"], r["contact"], r["education"] = m["name"], m["contact"], m["education"]
    r["headline"] = m.get("headline", "")  # user 2026-12-04: fixed "Software Engineer" line under the name
    if len(r.get("experience", [])) != len(m["experience"]):
        raise ValueError("resume.json must keep master.json's jobs (same count and order); only bullets change")
    for e, me in zip(r["experience"], m["experience"]):
        for k in ("company", "title", "start", "end", "location"):
            e[k] = me.get(k, "")
    return json.dumps(r, sort_keys=True) != before


def render(d: Path) -> tuple:
    r = load(d / "resume.json")
    if pin_static(r):
        (d / "resume.json").write_text(json.dumps(r, indent=2, ensure_ascii=False) + "\n")
    pdf = d / f"{r['name'].replace(' ', '_')}_Resume.pdf"
    from .resume import layout
    from .rules import check, format_checks
    lay = layout(r)
    pages = to_pdf(r, pdf, lay)
    (d / "rules.txt").write_text(format_checks(check(r, lay, pages, (d / "jd.txt").read_text())) + "\n")
    from .formtext import form_fields, format_fields
    f = form_fields(r)
    (d / "form_fields.txt").write_text(format_fields(f))
    (d / "form_fields.json").write_text(json.dumps(f, indent=2))
    return pdf, pages
