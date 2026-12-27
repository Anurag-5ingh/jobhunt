"""The user's resume rules (2026-11-17), checked against the rendered layout.

1. No summary. Headline = one short title line from master.json (user 2026-12-04: "Software Engineer").
2. Every job: exactly 5 bullets, each 1.5-2 rendered lines.
3. Projects: only the ones listed in data/resume_rules.json "projects", with their code link, exactly 3 bullets of 1.5-2 lines, showing the AI work.
4. Skills = 4 lines: Languages, Frameworks, Tools, Platforms (user 2026-12-04), concrete technologies only. Skills follow the JD: every JD hard skill the user's work backs (a bullet or master.json Skills names it) appears,
   plus at most MAX_UNBACKED JD skills nothing else on the resume supports (callback review 2026-11-23: recruiters
   reject resumes whose Skills list tools the experience never shows). Ordered/grouped for the JD.
5. One page, no big empty space at the bottom.
7. Fixed parts (user 2026-12-04): header, titles, dates, education, achievements and the 4 Skills line names come from
   master.json; every bullet stays 2 lines and every Skills line 1 line.
6. XYZ bullets (user, 2026-11-21): "accomplished X, measured by Y, by doing Z". Every bullet starts with an action verb;
   a project needs a number in all its bullets, every job in at least 4 of 5.
"""
from __future__ import annotations

import re

from .ats import LEXICON_FILE, _count, _flat, jd_keywords, load_lexicon, trim_jd
from .search import ROOT

from .profile import resume_rules
_R = resume_rules()   # data/resume_rules.json (personal) with defaults derived from resume/master.json
EXP_BULLETS, PROJ_BULLETS = _R["exp_bullets"], _R["proj_bullets"]
PROJECTS = list(_R["projects"])
PROJECT = PROJECTS[0] if PROJECTS else ""
MIN_LAST_LINE = 0.5   # 1.5 lines = the 2nd line at least half full
MIN_FILL = 0.97       # page used after spacing is stretched; below this the content is too short
AIRY_T = 0.7          # spacing stretched past this looks loose -> add a skill line or lengthen content
ROLE_WORDS = {"Backend", "Frontend", "Full stack", "APIs", "Web applications", "Cloud", "Automation"}  # fine in bullets
METRIC = re.compile(r"(?<![A-Za-z])\d[\d,.]*\s*(%|\+|x\b|K\b|M\b|ms\b|seconds?\b|hours?\b|minutes?\b|days?\b)|(?<![A-Za-z])\d{2,}(?![A-Za-z])")
VERB = re.compile(r"^([A-Z][a-z]+ed|Built|Led|Cut|Drove|Won|Ran|Grew|Wrote|Made|Set|Shipped|Took|Brought|Rebuilt|Spearheaded)\b")
EXP_METRICS, PROJ_METRICS = _R["exp_metrics"], _R["proj_metrics"]
MAX_UNBACKED = _R["max_unbacked"]     # JD tools/platforms in Skills that no bullet and no master.json skill backs
MASTER_FILE = ROOT / "resume" / "master.json"
CATEGORIES_FILE = ROOT / "data" / "skill_categories.json"
PRACTICE_CATS = {"Concepts", "Testing & Tools"}  # Agile, Scrum, Jira, JUnit, refactoring...: always defensible
AI_WORDS = re.compile(r"\b(AI|LLM|Hugging Face|embedding|RAG|model|GenAI|retrieval)", re.I)


def backed_skills(r: dict, kws, lex: dict) -> set:
    """JD keywords the resume can defend: named in a bullet or in master.json Skills, or a general practice
    (PRACTICE_CATS). Only concrete tools/platforms (Spark, PL/SQL, Azure, Helm...) can be unbacked."""
    import json
    master = json.loads(MASTER_FILE.read_text())
    cats = json.loads(CATEGORIES_FILE.read_text())
    text = _flat(" ".join(b for e in r.get("experience", []) + r.get("projects", []) for b in e.get("bullets", []))
                 + " " + " ".join(i for s in master.get("skills", []) for i in s["items"]))
    return {k for k in kws if cats.get(k, "Concepts") in PRACTICE_CATS or _count(lex[k], text)}


def _bullet_lines(bullets, lay, section, entry):
    return [b for b in lay["bullets"] if b["section"] == section and b["entry"].startswith(entry)][:len(bullets)]


def _line_rule(measured, label):
    out = []
    for i, b in enumerate(measured, 1):
        ok = b["lines"] == 2 and b["last_line"] >= MIN_LAST_LINE
        if b["lines"] < 2 or (b["lines"] == 2 and b["last_line"] < MIN_LAST_LINE):
            why = f"too short ({b['lines'] - 1 + b['last_line']:.2f} lines) - lengthen"
        elif b["lines"] > 2:
            why = f"too long ({b['lines'] - 1 + b['last_line']:.2f} lines) - shorten"
        else:
            why = f"{1 + b['last_line']:.2f} lines"
        out.append((ok, f"{label} bullet {i}: {why}"))
    return out


def has_metric(b: str) -> bool:
    return bool(METRIC.search(b))


def _xyz_rule(bullets, label, need):
    n = sum(has_metric(b) for b in bullets)
    weak = [i for i, b in enumerate(bullets, 1) if not VERB.match(b)]
    return [(n >= min(need, len(bullets)), f"{label}: {n}/{len(bullets)} bullets have a number (XYZ: need {need})"),
            (None if weak else True, f"{label}: every bullet starts with an action verb"
             + (f" (not: bullet {', '.join(map(str, weak))})" if weak else ""))]


def check(r: dict, lay: dict, pages: int, jd: str = "") -> list:
    """[(ok, message)]; ok=None is a warning."""
    out = [(not r.get("summary"), "no summary"), (len(r.get("headline", "")) <= 40, "headline: one short title line (from master.json)")]
    for e in r.get("experience", []):
        n = len(e.get("bullets", []))
        out.append((n == EXP_BULLETS, f"{e['company']}: {n} bullets (need {EXP_BULLETS})"))
        out += _line_rule(_bullet_lines(e.get("bullets", []), lay, "experience", e["company"]), e["company"])
        out += _xyz_rule(e.get("bullets", []), e["company"], EXP_METRICS)
    projects = r.get("projects", [])
    names = [p["name"] for p in projects]
    out.append((names == PROJECTS, f"projects: {', '.join(names) or 'none'} (need only {', '.join(PROJECTS) or 'none'})"))
    for p in projects:
        out.append((bool(p.get("url")), f"{p['name']}: code link"))
        n = len(p.get("bullets", []))
        out.append((n == PROJ_BULLETS, f"{p['name']}: {n} bullets (need {PROJ_BULLETS})"))
        out += _line_rule(_bullet_lines(p.get("bullets", []), lay, "project", p["name"]), p["name"])
        out += _xyz_rule(p.get("bullets", []), p["name"], PROJ_METRICS)
        ai = sum(bool(AI_WORDS.search(b)) for b in p.get("bullets", []))
        out.append((ai >= 2, f"{p['name']}: {ai}/{n} bullets show the AI work"))
    if jd:
        lex = load_lexicon(LEXICON_FILE)
        kws = jd_keywords(trim_jd(jd), lex)
        skills_text = _flat(" ".join(i for s in r.get("skills", []) for i in s["items"]))
        bullets_text = _flat(" ".join(b for e in r.get("experience", []) + r.get("projects", []) for b in e.get("bullets", [])))
        backed = backed_skills(r, kws, lex)
        import json
        sections = json.loads((ROOT / "data" / "skill_sections.json").read_text())  # user 2026-12-04: only these go in Skills
        missing = [k for k in backed if k in sections and not _count(lex[k], skills_text)
                   and not (k in ROLE_WORDS and _count(lex[k], bullets_text))]
        out.append((None if missing else True, "Skills section lists every backed JD hard skill"
                    + (f" (not in Skills: {', '.join(missing)})" if missing else "")))
        unbacked = [k for k in kws if k not in backed and _count(lex[k], skills_text)]
        out.append((None if len(unbacked) > MAX_UNBACKED else True,
                    f"{len(unbacked)} JD skills in Skills that no bullet backs (max {MAX_UNBACKED})"
                    + (f": {', '.join(unbacked)}" if unbacked else "")))
        role_jd = _flat(trim_jd(jd))
        extra = [i for s in r.get("skills", []) for i in s["items"]
                 if not any(_count(lex[k], i) and _count(lex[k], role_jd) for k in lex)]
        out.append((None if len(extra) > 8 else True, f"{len(extra)} skills not asked by the JD"
                    + (f": {', '.join(extra)}" if extra else "") + " (keep only strong core ones)"))
    # user 2026-12-04: the standard resume (master.json) is fixed; per JD only bullets and the items of the 4 Skills lines change
    import json as _j
    master = _j.loads(MASTER_FILE.read_text())
    cats = [s["category"] for s in r.get("skills", [])]
    want = [s["category"] for s in master.get("skills", [])]
    out.append((cats == want, f"Skills lines: {', '.join(cats)} (must stay {', '.join(want)})"))
    sk = {b["entry"]: b["lines"] for b in lay["bullets"] if b["section"] == "skills"}
    grew = [f"{c} ({sk[c]} lines)" for c in want if c in sk and sk[c] != 1]
    out.append((not grew, "every Skills line stays 1 line" + (f": {', '.join(grew)}" if grew else "")))
    same = all(r.get(k) == master.get(k) for k in ("name", "headline", "contact", "education", "achievements")) \
        and [(e["company"], e["title"], e.get("start"), e.get("end")) for e in r.get("experience", [])] == \
            [(e["company"], e["title"], e.get("start"), e.get("end")) for e in master.get("experience", [])]
    out.append((same, "header, titles, dates, education and achievements match the standard resume"))
    out.append((pages == 1, f"{pages} page(s) (need 1)"))
    out.append((lay["fill"] >= MIN_FILL, f"page {lay['fill'] * 100:.0f}% filled (need {MIN_FILL * 100:.0f}%)"))
    if lay["natural_fill"] > 1:
        out.append((False, f"content is {lay['natural_fill'] * 100:.0f}% of a page even at tightest spacing - shorten"))
    out.append((None if lay["t"] > AIRY_T else True, f"spacing stretch {lay['t']:.2f} (content {lay['natural_fill'] * 100:.0f}% of page)"
                + (" - looks airy, add content" if lay["t"] > AIRY_T else "")))
    return out


def format_checks(checks: list) -> str:
    return "Resume rules:\n" + "\n".join(f"  [{'ok' if ok else 'WARN' if ok is None else 'FAIL'}] {m}" for ok, m in checks)
