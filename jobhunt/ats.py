"""ATS match score: resume vs job description, modelled on Jobscan-style keyword screens.

What makes it trustworthy:
- It scores the text extracted from the rendered PDF (what the ATS parser reads), not resume.json.
- Keywords match literally, plus exact synonyms only ("Postgres" = PostgreSQL, but "monitoring" is not Observability).
- Company blurbs, benefits and EEO text are cut from the JD before scoring.
- Parse checks catch things that silently break parsing (lost text, missing contact info, link-only URLs, extra pages).

Weights: hard skills 50, soft skills 10, job title 15, years 15, education 10.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from .resume import to_text

DATA = Path(__file__).resolve().parent.parent / "data"
LEXICON_FILE = DATA / "skills.json"
SOFT_FILE = DATA / "soft_skills.json"

# Short/ambiguous terms only count when written in their canonical case ("Go", not "go ahead").
CASE_SENSITIVE = {"Go", "C", "REST", "Swift", "Rust", "Spark", "Lambda", "Git", "Spring", "Spring Boot", "Express",
                  "Rails", "Helm", "ELK", "Jest", "Chef", "Vault", "Puppet", "HTTP", "SOLID", "Cucumber", "IAM", "VPC"}

REQ_HEADINGS = r"(requirement|qualification|what you.ll need|what we.re looking for|must have|you have|you bring|skills|experience)"
PREF_HEADINGS = r"(preferred|nice to have|bonus|good to have|plus)"
ROLE_HEADINGS = (r"(role|responsibilit|what you.?ll do|what you will do|you will|requirement|qualification|need|must have|"
                 r"skills|experience|who you are|you are|looking for|nice to have|preferred|bonus|job description|"
                 r"opportunity|key|day to day|tech stack|about the team)")
BOILER_HEADINGS = (r"(about (us|the company)|^about \w+( \w+)?$|who (are )?we|what (do )?we offer|benefits|perks|why join|"
                   r"life at|our (mission|values|culture|story)|equal (employment )?opportunit|diversity|privacy|"
                   r"disclaimer|great place|world authority|ready to grow|how we work)")
BOILER_LINES = re.compile(r"equal (employment )?opportunit|reasonable accommodation|regardless of race|without regard to|"
                          r"applicant privacy|requisition id|recruitment notice|back button", re.I)
TITLE_STOPWORDS = {"senior", "sr", "junior", "jr", "staff", "principal", "lead", "i", "ii", "iii", "iv", "1", "2", "3",
                   "the", "and", "of", "india", "remote", "hybrid", "a", "an", "with", "for", "in"}
WEIGHTS = {"hard_skills": 0.50, "soft_skills": 0.10, "title": 0.15, "experience": 0.15, "education": 0.10}


def _pattern(term: str) -> re.Pattern:
    flags = 0 if term in CASE_SENSITIVE else re.I
    plural = r"(?:s|es)?" if term[-1].isalpha() else ""  # "microservice" = "microservices", "communication" = "communications"
    return re.compile(r"(?<![\w.+#])" + re.escape(term) + plural + r"(?![\w+#])", flags)


def load_lexicon(path: Path = LEXICON_FILE) -> dict:
    """canonical term -> [patterns for the term and its exact synonyms]"""
    lex = json.loads(path.read_text())
    return {canon: [_pattern(canon)] + [_pattern(a) for a in aliases] for canon, aliases in lex.items()}


def _flat(text: str) -> str:
    """One line, single spaces: PDF extraction wraps lines mid-phrase ("Spring\\nBoot")."""
    return re.sub(r"\s+", " ", text.replace("­", "").replace("ﬁ", "fi").replace("ﬂ", "fl"))


def _loose(phrase: str) -> re.Pattern:
    """The JD's own wording, tolerant of plural and hyphen/space differences."""
    words = [re.escape(w) for w in re.split(r"[\s-]+", phrase.rstrip("s")) if w]
    return re.compile(r"(?<![\w.+#])" + r"[\s-]?".join(words) + r"(?:s|es)?(?![\w+#])", re.I)


def _count(pats, text) -> int:
    return sum(len(p.findall(text)) for p in pats)


def _is_heading(line: str) -> bool:
    s = line.strip()
    return 0 < len(s) < 70 and not re.match(r"[-•*–\d]", s) and (s.endswith((":", "?")) or not s.endswith("."))


def trim_jd(jd: str) -> str:
    """Drop company blurb, benefits, EEO and privacy text; keep the role, duties and requirements."""
    keep, mode = [], True
    # LinkedIn's new job page gives the whole JD as one line (2026-12-03): one EEO phrase dropped all of it.
    # Split very long lines into sentences so only the boilerplate sentences go.
    lines = []
    for line in jd.splitlines():
        lines += re.split(r"(?<=[.!?])\s+(?=[A-Z])", line) if len(line) > 400 else [line]
    for line in lines:
        low = line.strip().lower().rstrip(":?! ")
        if _is_heading(line) and len(low.split()) <= 8:
            if re.search(ROLE_HEADINGS, low):
                mode = True
            elif re.search(BOILER_HEADINGS, low):
                mode = False
        if mode and not BOILER_LINES.search(line):
            keep.append(line)
    return "\n".join(keep)


def _sections(jd: str):
    """Split JD into (required-ish text, preferred text) using common headings."""
    req, pref, mode = [], [], None
    for line in jd.splitlines():
        low = line.lower().strip()
        if len(low) < 60 and re.search(PREF_HEADINGS, low):
            mode = "pref"
        elif len(low) < 60 and re.search(REQ_HEADINGS, low):
            mode = "req"
        (pref if mode == "pref" else req).append(line)
    return _flat("\n".join(req)), _flat("\n".join(pref))


def jd_keywords(jd: str, lex: dict) -> dict:
    req, pref = _sections(jd)
    out = {}
    for canon, pats in lex.items():
        n_req, n_pref = _count(pats, req), _count(pats, pref)
        if n_req + n_pref == 0:
            continue
        forms = sorted({m.group(0) for p in pats for m in p.finditer(req + " " + pref)}, key=len)
        w = (1.0 + 0.5 * min(n_req, 3)) if n_req else 0.6
        out[canon] = {"weight": round(w, 2), "count": n_req + n_pref, "preferred_only": n_req == 0, "jd_forms": forms}
    return out


def resume_years(r: dict) -> float:
    months = set()
    for e in r.get("experience", []):
        try:
            s = datetime.strptime(e["start"], "%b %Y")
            end = datetime.now() if e.get("end", "").lower() in ("present", "current", "") else datetime.strptime(e["end"], "%b %Y")
        except (KeyError, ValueError):
            continue
        y, m = s.year, s.month
        while (y, m) <= (end.year, end.month):
            months.add((y, m))
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return round(len(months) / 12, 1)


def _norm_title(t: str) -> str:
    t = re.sub(r"\(.*?\)", " ", t.lower())  # "(React + Java)" is a tech list, not the role
    # "..._3-6 Yrs_Bangalore/Pune" (TSYS 2026-11-26): years, cities and separators are not role words
    t = re.sub(r"[_|/]", " ", t)
    t = re.sub(r"\b\d+\s*(?:-|to)?\s*\d*\s*\+?\s*(?:yrs?|years?)\b", " ", t)
    t = re.sub(r"\b(bangalore|bengaluru|pune|hyderabad|gurgaon|gurugram|noida|delhi|mumbai|chennai|india|remote|hybrid|onsite)\b", " ", t)
    for a, b in (("full stack", "fullstack"), ("full-stack", "fullstack"), ("back end", "backend"), ("back-end", "backend"),
                 ("front end", "frontend"), ("front-end", "frontend"), ("dev ops", "devops"), ("sde", "software development engineer")):
        t = t.replace(a, b)
    # abbreviations (Visa "Sr. SW Engineer", 2026-11-26)
    t = re.sub(r"\bsr\.?(?=\s)", "senior", t); t = re.sub(r"\bjr\.?(?=\s)", "junior", t)
    t = re.sub(r"\bsw\b", "software", t); t = re.sub(r"\bengr\b", "engineer", t)
    return t


def _title_words(t: str):
    return {w for w in re.findall(r"[a-z+#.]+", _norm_title(t)) if w not in TITLE_STOPWORDS and w.strip(".")}


def _match_terms(lex: dict, kws: dict, text: str, bank: str = ""):
    matched, missing, wording = [], [], []
    for canon, info in sorted(kws.items(), key=lambda kv: -kv[1]["weight"]):
        if _count(lex[canon], text):
            matched.append(canon)
            if not any(_loose(f).search(text) for f in info["jd_forms"]):
                wording.append({"keyword": canon, "jd_says": info["jd_forms"][0]})
        else:
            missing.append({"keyword": canon, "weight": info["weight"], "count": info["count"],
                            "preferred_only": info["preferred_only"], "in_skills_bank": bool(bank and _count(lex[canon], bank))})
    total = sum(k["weight"] for k in kws.values())
    pct = 100 * sum(kws[m]["weight"] for m in matched) / total if total else 100
    return pct, matched, missing, wording


def score(resume: dict, jd: str, jd_title: str = "", text: str = None) -> dict:
    """text = what the ATS reads (PDF extraction); falls back to resume.json text."""
    from .fit import required_years
    source = "pdf" if text else "json"
    text = _flat(text or to_text(resume))
    role_jd = trim_jd(jd)
    bank = " ".join(resume.get("skills_bank", {}).get("items", []))

    hard_lex, soft_lex = load_lexicon(LEXICON_FILE), load_lexicon(SOFT_FILE)
    hard_kws, soft_kws = jd_keywords(role_jd, hard_lex), jd_keywords(role_jd, soft_lex)
    hard_pct, hard_ok, hard_missing, wording = _match_terms(hard_lex, hard_kws, text, bank)
    soft_pct, soft_ok, soft_missing, _ = _match_terms(soft_lex, soft_kws, text)

    if not jd_title and jd.strip():
        jd_title = jd.strip().splitlines()[0]
    tw = _title_words(jd_title)
    have = _title_words(" ".join([resume.get("headline", "")] + [e.get("title", "") for e in resume.get("experience", [])]))
    title_score = 100 * len(tw & have) / len(tw) if tw else 100

    need, have_yrs = required_years(role_jd), resume_years(resume)
    exp_score = 100 if not need else min(100, 100 * have_yrs / need)

    wants_degree = re.search(r"bachelor|b\.?tech|b\.?e\b|degree|graduate|computer science", role_jd, re.I)
    edu_score = 100 if (not wants_degree or resume.get("education")) else 0

    parts = {"hard_skills": hard_pct, "soft_skills": soft_pct, "title": title_score,
             "experience": exp_score, "education": edu_score}
    overall = sum(WEIGHTS[k] * v for k, v in parts.items())
    return {
        "overall": round(overall),
        "scored_from": source,
        "parts": {k: round(v) for k, v in parts.items()},
        "jd_title": jd_title,
        "title_missing": sorted(tw - have),
        "years": {"required": need, "resume": have_yrs},
        "matched": hard_ok, "missing": hard_missing, "use_jd_wording": wording,
        "soft_matched": soft_ok, "soft_missing": soft_missing,
        "other_terms": other_terms(role_jd, hard_lex, text),
    }


def other_terms(jd: str, lex: dict, resume_text: str, n: int = 12):
    """Tech-looking tokens in the JD that the lexicon doesn't know; for manual review (not scored)."""
    known = {p.pattern.lower() for pats in lex.values() for p in pats}
    common = {"We", "You", "Our", "The", "This", "In", "As", "If", "For", "With", "And", "To", "Your", "At", "On", "Who",
              "What", "Why", "How", "About", "Job", "Role", "Team", "Equal", "Opportunity", "India", "Bangalore", "Bengaluru",
              "II", "III", "IV", "VI", "LI", "ID", "NYSE"}
    counts = {}
    for t in re.findall(r"\b[A-Z][A-Za-z0-9+#.]{1,}(?:[A-Z0-9][A-Za-z0-9+#.]*)?\b", jd):
        if t in common or len(t) < 2 or re.match(r"(LI|SS)\d*$", t) or any(re.escape(t.lower()) in k for k in known):
            continue
        if not (re.search(r"[A-Z].*[A-Z]|\d", t[1:]) or t.isupper()):  # CamelCase, ACRONYM or has digit
            continue
        counts[t] = counts.get(t, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: -kv[1])
    return [{"term": t, "count": c, "on_resume": t.lower() in resume_text.lower()} for t, c in ranked[:n]]


def parse_checks(pdf: dict, resume: dict) -> list:
    """[(ok, message)] for problems that make a real ATS parser lose information."""
    text = pdf["text"]
    flat = _flat(text).lower()
    out = [(pdf["pages"] == 1, f"{pdf['pages']} page(s); must be 1"),
           (bool(re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text)), "email readable in text"),
           (bool(re.search(r"\+?\d[\d\s-]{8,}\d", text)), "phone readable in text")]
    for heading in ("experience", "education", "skills"):
        out.append((bool(re.search(rf"^\s*{heading}\s*$", text, re.I | re.M)), f"standard '{heading.title()}' heading found"))
    for e in resume.get("experience", []):
        found = all(_flat(x).lower() in flat for x in (e.get("company", ""), e.get("title", ""), e.get("start", "")))
        out.append((found, f"{e.get('title')} @ {e.get('company')} with dates readable"))
    words = re.findall(r"[a-z0-9]{3,}", to_text(resume).lower())
    lost = sorted({w for w in words if w not in flat})
    cover = 100 * (1 - len([w for w in words if w in lost]) / max(1, len(words)))
    out.append((cover >= 98, f"{cover:.0f}% of resume words survive PDF extraction" + (f" (lost: {', '.join(lost[:8])})" if lost else "")))
    bad = len(re.findall(r"[�-]", text))
    out.append((bad == 0, "no unreadable glyphs" if not bad else f"{bad} unreadable glyphs (font/encoding problem)"))
    # contact links are label-only on purpose (user, 2026-11-21: the header stays exactly like the original resume)
    return out


def format_report(rep: dict, checks: list = None) -> str:
    p = rep["parts"]
    src = "rendered PDF" if rep["scored_from"] == "pdf" else "resume.json (render to score the PDF)"
    lines = [f"ATS score: {rep['overall']}/100  (hard skills {p['hard_skills']}, soft skills {p['soft_skills']}, "
             f"title {p['title']}, experience {p['experience']}, education {p['education']})  [scored from {src}]",
             f"JD title: {rep['jd_title']}" + (f"  (title words not on resume: {', '.join(rep['title_missing'])})"
                                               if rep["title_missing"] else ""),
             f"Years: required {rep['years']['required']}, resume {rep['years']['resume']}",
             f"Hard skills matched ({len(rep['matched'])}/{len(rep['matched']) + len(rep['missing'])}): {', '.join(rep['matched'])}"]
    if rep["missing"]:
        lines.append("Hard skills missing:")
        for m in rep["missing"]:
            tag = "IN SKILLS BANK - add it" if m["in_skills_bank"] else "add if it fits"
            pref = ", preferred" if m["preferred_only"] else ""
            lines.append(f"  - {m['keyword']} (w={m['weight']}, x{m['count']}{pref}) -> {tag}")
    if rep["use_jd_wording"]:
        lines.append("Matched by synonym; use the JD's exact wording somewhere: " + ", ".join(
            f"{w['keyword']} -> \"{w['jd_says']}\"" for w in rep["use_jd_wording"]))
    n_soft = len(rep["soft_matched"]) + len(rep["soft_missing"])
    lines.append(f"Soft skills matched ({len(rep['soft_matched'])}/{n_soft}): {', '.join(rep['soft_matched']) or '-'}"
                 + (f"; missing: {', '.join(m['keyword'] for m in rep['soft_missing'])}" if rep["soft_missing"] else ""))
    if rep["other_terms"]:
        lines.append("Other JD terms to review: " + ", ".join(
            f"{t['term']}{'*' if t['on_resume'] else ''}" for t in rep["other_terms"]) + "  (* = already on resume)")
    if checks:
        lines.append("Parse checks:")
        for ok, msg in checks:
            lines.append(f"  [{'ok' if ok else 'WARN' if ok is None else 'FAIL'}] {msg}")
    return "\n".join(lines)
