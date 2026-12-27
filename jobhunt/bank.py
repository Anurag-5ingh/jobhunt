"""Bullet bank + auto-compose: build a JD-specific resume from approved bullet variants instead of editing by hand.

Every job on the resume has fixed slots (one per master.json bullet; e.g. a backend job: delivery, microservices, cloud,
migration, optimisation) and so does each project listed in data/resume_rules.json. Each tailored or submitted resume
reworded those same slots with different JD keywords. The bank collects every variant per slot (from master.json, every
resume/applied/*/*/resume.json and resume/tailored/*/resume.json), measures each one once (1.5-2 rendered lines), and
caches the result in data/bullet_bank.json.

compose() then picks, per slot, the variant covering the most JD keywords not already covered, builds the Skills
section from the JD's hard skills the user's work backs (+ at most rules.MAX_UNBACKED others) plus a few core ones, renders, re-checks every rule and falls back to the master
bullet for any slot that fails. A mixed JD (Java + Spring Boot + JS + DevOps) gets the Java/Spring variant of one
slot, the TypeScript variant of another and the CI/CD variant of a third: nothing is pasted from a single old resume.

Truthfulness: only text already in the bank (all of it the user's real work, reworded) is ever used. New wording is
written by hand in resume.json and joins the bank automatically after the application is archived.
"""
from __future__ import annotations

import copy
import glob
import json
import re
from pathlib import Path

from .ats import LEXICON_FILE, _count, _flat, jd_keywords, load_lexicon, trim_jd
from .fit import LANG_SKILLS_BLOCKED
from .resume import layout, load
from .rules import MAX_UNBACKED, ROLE_WORDS, backed_skills, has_metric
from .search import ROOT

BANK_FILE = ROOT / "data" / "bullet_bank.json"
CATEGORIES_FILE = ROOT / "data" / "skill_categories.json"
MASTER = ROOT / "resume" / "master.json"
from .rules import PROJECT, _R
# data/resume_rules.json "cutover": {job key: unix mtime}: variants of that job in resumes older than this are ignored
# (used when a job's bullets were rewritten and old wording must not come back).
CUTOVER = {k: float(v) for k, v in _R.get("cutover", {}).items()}
MIN_SIM = 0.3          # a variant must share this much vocabulary with its slot's master bullet
MAX_EXTRAS = 14         # core skills the JD does not name (user 2026-12-04: 4 full lines like the original resume)
SECTIONS_FILE = ROOT / "data" / "skill_sections.json"
# user 2026-12-04: Skills = exactly these 4 lines (like the original resume), concrete technologies only, saved as a rule
# Skills line names = master.json skills categories (software: Languages, Frameworks, Tools, Platforms; an accountant might use
# Accounting, Software, Certifications...). CORE = skills kept when the JD doesn't name them: data/resume_rules.json
# "core_skills" {line: [items]}, else the first 5 items of each master.json line.
def _master_skills() -> list:
    return json.loads(MASTER.read_text()).get("skills", []) if MASTER.exists() else []


CAT_ORDER = [s["category"] for s in _master_skills()] or ["Skills"]
CORE = _R.get("core_skills") or {s["category"]: [i.split(" (")[0] for i in s["items"][:5]] for s in _master_skills()}
CORE = {c: CORE.get(c, []) for c in CAT_ORDER}
AWS_SERVICES = ["Lambda", "S3", "EC2", "ECS", "EKS", "Step Functions", "API Gateway", "CloudWatch", "CloudFormation", "IAM"]
# How a canonical lexicon term is written in the Skills section (still matches the term's pattern).
DISPLAY = {}
# data/resume_rules.json "lead_verbs": {job key: [verbs]}: that job's bullets must open with one of them.
ENGINEERING_LEAD = {k: tuple(v) for k, v in _R.get("lead_verbs", {}).items()}  # data/resume_rules.json
# callback review 2026-12-03 (user approved): bullets read like the original resume, no stuffed soft-skill phrases.
PADDING = re.compile(r"self-starter|analytical skills|attention to detail|detail-oriented|innovative|customer-focused|"
                     r"technical leadership|mentoring|problem-solving|fast-paced|strong communication|team player|passion|"
                     r"in collaboration with|documenting|NLP and machine learning|Generative AI-powered|self-starter|with strong analytical|Pandas and NumPy feature prep", re.I)
STOP = set("a an and the of to for in on with from through by using across into as at or their its that this "
           "while each was were is are be".split())


def _words(s: str) -> set:
    return {w for w in re.findall(r"[a-z0-9+#/.]+", s.lower()) if w not in STOP and len(w) > 1}


def _sim(a: str, b: str) -> float:
    x, y = _words(a), _words(b)
    return len(x & y) / max(1, len(x | y))


def _nums(s: str) -> set:
    return set(re.findall(r"\d[\d,.]*\d|\d", s))


def _job_key(company: str) -> str:
    return company.split()[0]


def _sources() -> list:
    files = sorted(glob.glob(str(ROOT / "resume" / "applied" / "*" / "*" / "resume.json")))
    files += sorted(f for f in glob.glob(str(ROOT / "resume" / "tailored" / "*" / "resume.json")) if "/tailored/_" not in f)
    return [MASTER] + files


def _entries(r: dict):
    """(job key, bullets) for every experience entry and the project from data/resume_rules.json."""
    for e in r.get("experience", []):
        yield _job_key(e["company"]), e.get("bullets", [])
    for p in r.get("projects", []):
        if p.get("name") == PROJECT:
            yield PROJECT, p.get("bullets", [])


def _measure(master: dict, texts_by_job: dict) -> dict:
    """text -> True when it renders to 1.5-2 lines. All of a job's variants are measured in one layout pass."""
    if not any(texts_by_job.values()):
        return {}
    r = copy.deepcopy(master)
    for e in r["experience"]:
        e["bullets"] = texts_by_job.get(_job_key(e["company"]), [])
    for p in r["projects"]:
        if p["name"] == PROJECT:
            p["bullets"] = texts_by_job.get(PROJECT, [])
    out = {}
    lay = layout(r)
    for job, texts in texts_by_job.items():
        measured = [b for b in lay["bullets"] if b["entry"].startswith(job)]
        for t, b in zip(texts, measured):
            out[t] = b["lines"] == 2 and b["last_line"] >= 0.5
    return out


def build(verbose: bool = False) -> dict:
    """Harvest every variant, assign it to a slot, measure new ones; keeps manual entries and cached measurements."""
    master = load(MASTER)
    old = json.loads(BANK_FILE.read_text()) if BANK_FILE.exists() else {}
    cache = {v["text"]: v for job in old.get("jobs", {}).values() for slot in job for v in slot}
    anchors = dict(_entries(master))
    bank = {job: [[] for _ in bullets] for job, bullets in anchors.items()}
    seen, rejected = set(), []

    def add(job, text, src):
        if (job, text) in seen:
            for v in (v for slot in bank[job] for v in slot if v["text"] == text):
                v["uses"] += 1
            return
        if PADDING.search(text):
            rejected.append((job, src, "padded wording: " + text[:60]))
            return
        if job in ENGINEERING_LEAD and not text.startswith(ENGINEERING_LEAD[job]):
            rejected.append((job, src, "non-engineering lead: " + text[:60]))
            return
        sims = [_sim(text, a) for a in anchors[job]]
        i = max(range(len(sims)), key=sims.__getitem__)
        runner_up = max([s for j, s in enumerate(sims) if j != i], default=0)
        if sims[i] < MIN_SIM or runner_up >= MIN_SIM * 0.8:  # unrelated, or two slots merged into one bullet
            rejected.append((job, src, text[:80]))
            return
        if _nums(text) != _nums(anchors[job][i]):  # user 2026-12-04: metrics must match the standard resume exactly
            rejected.append((job, src, "metrics differ from the standard resume: " + text[:60]))
            return
        seen.add((job, text))
        bank[job][i].append({"text": text, "src": src, "uses": 1, "ok": cache.get(text, {}).get("ok")})

    for f in _sources():
        src = "master" if f == MASTER else str(f).split("/resume/")[1].rsplit("/", 1)[0]
        mtime = None if f == MASTER else Path(f).stat().st_mtime
        for job, bullets in _entries(load(f)):
            if mtime is not None and job in CUTOVER and mtime < CUTOVER[job]:  # job rewritten since: drop older wording
                continue
            if job in bank:
                for b in bullets:
                    add(job, b, src)
    for v in (v for job in old.get("jobs", {}).values() for slot in job for v in slot if v.get("src") == "manual"):
        for job in bank:
            if any(v["text"] == x["text"] for slot in old["jobs"].get(job, []) for x in slot):
                add(job, v["text"], "manual")
    todo = {job: [v["text"] for slot in slots for v in slot if v["ok"] is None] for job, slots in bank.items()}
    for t, ok in _measure(master, todo).items():
        for v in (v for slots in bank.values() for slot in slots for v in slot if v["text"] == t):
            v["ok"] = ok
    data = {"_note": "Generated by `jobhunt bank`. Bullet variants per resume slot; ok = renders 1.5-2 lines. "
                     "Add your own variant with src 'manual' and re-run `jobhunt bank`.",
            "jobs": bank, "rejected": rejected}
    BANK_FILE.write_text(json.dumps(data, indent=1))
    if verbose:
        for job, slots in bank.items():
            print(f"{job}: " + ", ".join(f"slot {i + 1}: {sum(v['ok'] for v in s)}/{len(s)} ok" for i, s in enumerate(slots)))
        for job, src, t in rejected:
            print(f"  rejected ({job}, {src}): {t}...")
    return data


def _kw_hits(text: str, lex: dict, kws: dict) -> set:
    flat = _flat(text)
    return {k for k in kws if _count(lex[k], flat)}


def pick_bullets(master: dict, bank: dict, kws: dict, lex: dict) -> tuple:
    """Greedy per slot: most JD weight not yet covered; ties go to the master wording, then the most-used variant."""
    r = copy.deepcopy(master)
    covered, picks = set(), []
    entries = [(_job_key(e["company"]), e) for e in r["experience"]]
    entries += [(PROJECT, p) for p in r["projects"] if p["name"] == PROJECT]
    for job, e in entries:
        slots = bank["jobs"].get(job, [])
        chosen = []
        for i, slot in enumerate(slots):
            options = [v for v in slot if v["ok"]] or [{"text": e["bullets"][i], "src": "master", "uses": 1}]
            if has_metric(e["bullets"][i]):  # XYZ rule: when the master bullet has a number, only numbered variants
                options = [v for v in options if has_metric(v["text"])] or [{"text": e["bullets"][i], "src": "master", "uses": 1}]
            def gain(v):
                hits = _kw_hits(v["text"], lex, kws) - covered
                return (sum(kws[k]["weight"] for k in hits), v["src"] == "master", v["uses"])
            best = max(options, key=gain)
            covered |= _kw_hits(best["text"], lex, kws)
            chosen.append(best["text"])
            picks.append((job, i + 1, best["src"], round(gain(best)[0], 2)))
        e["bullets"] = chosen
    return r, covered, picks


def build_skills(master: dict, kws: dict, cats: dict, n_extras: int = MAX_EXTRAS, skip: set = frozenset(),
                 backed: set = None) -> tuple:
    """The 4 Skills lines (Languages, Frameworks, Tools, Platforms; cats = data/skill_sections.json). JD technologies
    first by JD weight, then core ones up to n_extras. Concepts/practices (REST, Agile, CI/CD, RAG...) have no
    section and never go in Skills (user 2026-12-04: technical only). backed = JD skills the bullets/master.json
    show: all go in, plus only the MAX_UNBACKED heaviest of the rest (callback review 2026-11-23). AWS services
    are written as "AWS (Lambda, S3, ...)"."""
    order_k = sorted(kws, key=lambda k: -kws[k]["weight"])
    if backed is not None:
        unbacked = [k for k in order_k if k not in backed and k in cats]
        # credentials (degrees, certifications, licences) are facts: never listed unless the resume already shows them
        never = {k for k in unbacked if re.search(r"certif|licen|degree|qualif|education", cats[k], re.I)}
        unbacked = [k for k in unbacked if k not in never]
        skip = set(skip) | never | set(unbacked[MAX_UNBACKED:])
    names = [k for k in order_k if k not in skip and k in cats]
    inside = {n for n in names for m in names if n != m and re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", m, re.I)}
    groups = {c: [] for c in CAT_ORDER}
    for k in names:
        if k not in inside:
            groups[cats[k]].append(k)
    have = {i.lower() for items in groups.values() for i in items}
    extras = []
    queue = {c: [i for i in CORE[c] if i.lower() not in have] for c in CAT_ORDER}
    while len(extras) < n_extras and any(queue.values()):  # round-robin so every one of the 4 lines gets core skills
        for c in sorted(CAT_ORDER, key=lambda c: len(groups[c])):
            if queue[c] and len(extras) < n_extras:
                i = queue[c].pop(0)
                groups[c].append(i)
                extras.append(i)
                have.add(i.lower())
    plat = groups.get("Platforms", [])
    svcs = [x for x in plat if x in AWS_SERVICES]
    if svcs:  # software resumes: fold AWS services into one "AWS (Lambda, S3...)" item
        rest = [x for x in plat if x not in AWS_SERVICES and x != "AWS"]
        groups["Platforms"] = [f"AWS ({', '.join(svcs)})"] + rest
    for c in CAT_ORDER:  # the 4 lines always appear (user 2026-12-04)
        if not groups[c]:
            groups[c] = CORE[c][:3]
    return [{"category": c, "items": groups[c]} for c in CAT_ORDER], extras


def bold_terms(r: dict, kws: dict, lex: dict, master: dict) -> list:
    """Showcase terms to bold (user, 2026-12-04): the JD's heaviest hard skills as they are written in the bullets,
    then master.json's own showcase list. resume._bold takes at most 2 per bullet, in this order."""
    bullets = [b for e in r["experience"] + r["projects"] for b in e["bullets"]]
    out = []
    for k in sorted(kws, key=lambda k: -kws[k]["weight"]):
        if k.lower() in {"backend", "cloud", "automation", "apis", "api", "software engineering", "scalability", "security", "agile", "collaboration", "documentation", "frontend"}:
            continue  # generic words: bolding them adds noise
        for pat in lex[k]:
            for b in bullets:
                m = pat.search(b)
                if m and m.group(0) not in out:
                    out.append(m.group(0))
    # recruiter review 2026-12-04: lone words ("RESTful", "monitoring") look scattered; master's showcase phrases that
    # contain a JD skill come first, then the JD's own terms, then the rest of master's phrases
    mb = master.get("bold_terms", [])
    jd_phrases = [t for t in mb if any(o.lower() in t.lower() for o in out)]
    return jd_phrases + [t for t in out if t not in jd_phrases] + [t for t in mb if t not in jd_phrases]


def master_skills(master: dict) -> set:
    return {i.lower() for s in master.get("skills", []) for i in s["items"]}


def compose(d, log=print) -> dict:
    """Write d/resume.json from the bank for d/jd.txt, render it, and fix what the rules flag. Returns a summary."""
    from .rules import check
    from .tailor import render, report
    master = load(MASTER)
    stale = not BANK_FILE.exists() or any(Path(f).stat().st_mtime > BANK_FILE.stat().st_mtime for f in _sources())
    bank = build() if stale else json.loads(BANK_FILE.read_text())
    lex = load_lexicon(LEXICON_FILE)
    cats = {k: v for k, v in json.loads(SECTIONS_FILE.read_text()).items() if not k.startswith("_")}
    jd = (d / "jd.txt").read_text()
    kws = {k: v for k, v in jd_keywords(trim_jd(jd), lex).items() if k not in LANG_SKILLS_BLOCKED}
    r, covered, picks = pick_bullets(master, bank, kws, lex)
    bullet_text = " ".join(b for e in r["experience"] + r["projects"] for b in e["bullets"])
    skip = {k for k in ROLE_WORDS & set(kws) if _count(lex[k], _flat(bullet_text))}
    backed = backed_skills(r, kws, lex)
    if (d / "resume.json").exists():
        (d / "resume.prev.json").write_text((d / "resume.json").read_text())

    n_extras, attempts = MAX_EXTRAS, 0
    while True:
        attempts += 1
        r["skills"], extras = build_skills(master, kws, cats, n_extras, skip, backed)
        if len(kws) < 5:  # JD with no role text (Vanguard 2026-12-04): a 2-line Skills section makes render stretch every bullet past 2 lines
            r["skills"], extras = copy.deepcopy(master["skills"]), []
        lay = layout(r)
        for _ in range(12):  # user 2026-12-04: each Skills line stays 1 line; drop the line's last (least JD-relevant) items
            long = [b["entry"] for b in lay["bullets"] if b["section"] == "skills" and b["lines"] > 1]
            if not long:
                break
            for sec in r["skills"]:
                if sec["category"] in long and len(sec["items"]) > 1:
                    sec["items"].pop()
            lay = layout(r)
        (d / "resume.json").write_text(json.dumps(r, indent=2))
        checks = check(r, lay, 1, jd)
        too_long = lay["natural_fill"] > 1
        if too_long and n_extras > 0 and attempts < 12:
            n_extras -= 1
            continue
        break
    for (ok, msg) in checks:  # a slot that still fails falls back to the master bullet (always 1.5-2 lines)
        m = re.match(r"(.+?) bullet (\d+): too", msg)
        if ok is False and m:
            job, i = _job_key(m.group(1)), int(m.group(2)) - 1
            for e in r["experience"] + r["projects"]:
                if _job_key(e.get("company", e.get("name", ""))) == job:
                    base = next(x for x in master["experience"] + master["projects"]
                                if _job_key(x.get("company", x.get("name", ""))) == job)
                    e["bullets"][i] = base["bullets"][i]
            log(f"  fallback to master wording: {m.group(1)} bullet {i + 1}")
    r["bold_terms"] = bold_terms(r, kws, lex, master)
    (d / "resume.json").write_text(json.dumps(r, indent=2))
    pdf, pages = render(d)
    rep_txt = report(d)
    rep = json.loads((d / "report.json").read_text())
    rules = (d / "rules.txt").read_text()
    new_skills = [i for s in r["skills"] for i in s["items"] if i.lower() not in master_skills(master)]
    return {"pdf": str(pdf), "pages": pages, "score": rep.get("overall"), "picks": picks,
            "fails": [l.strip() for l in rules.splitlines() if "[FAIL]" in l] + [l.strip() for l in rep_txt.splitlines() if "[FAIL]" in l],
            "warns": [l.strip() for l in rules.splitlines() if "[WARN]" in l],
            "uncovered_in_bullets": sorted(set(kws) - covered), "new_skills": new_skills,
            "left_out": [k for k in sorted(kws, key=lambda k: -kws[k]["weight"]) if k not in backed][MAX_UNBACKED:]}
