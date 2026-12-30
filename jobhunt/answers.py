"""Answer bank: one lookup for every application-form question, plus the per-job apply pack.

answer(question, options, company) checks, in order:
  1. standard questions (notice, CTC, experience, visa, relocation, EEO, links, education...) answered from data/answers.json;
  2. the 'learned' list in data/answers.json (questions the user answered once), matched on wording;
and maps the answer onto the form's options when they are given (Yes/No, ranges such as "0-15 days", closest label).
Below MIN_CONF it returns answer=None and source='ASK': the question goes to the user and then into 'learned'.

applypack(workspace) writes <workspace>/applypack.json with every value a form needs (identity, links, work entries
from form_fields.json, education, salary, notice, resume PDF) and runs the pre-browser checks: PDF present and newer
than resume.json, no FAIL in the resume rules or parse checks, ATS >= 80, not already applied to this company+title,
whether a portal account already exists. Any 'errors' entry means: stop and fix before opening the browser.
"""
from __future__ import annotations

import json
import re
from datetime import date

from .search import ROOT

ANSWERS = ROOT / "data" / "answers.json"
ACCOUNTS = ROOT / "data" / "accounts.json"
COMPANIES = ROOT / "data" / "companies.json"
MIN_CONF = 0.55
ATS_MIN = 80     # below this: ERROR, don't submit
ATS_TARGET = 90  # user 2026-11-26: get every tailored resume to 90+ before applying
STOP = set("a an the of to for in on with from your you are is do does have has will be by at or and any this that "
           "please what which how as currently".split())


def _words(s: str) -> set:
    s = re.sub(r"<company>", " company ", s.lower())
    return {w for w in re.findall(r"[a-z0-9+#]+", s) if w not in STOP}


def _sim(a: str, b: str) -> float:
    x, y = _words(a), _words(b)
    return len(x & y) / max(1, min(len(x), len(y))) * (0.5 + 0.5 * len(x & y) / max(1, len(x | y)))


def expected_ctc_lpa(a: dict, company: str = "") -> tuple:
    """(lpa, why): work.expected_ctc_big_lpa for companies tagged bigtech (when set), else work.expected_ctc_lpa."""
    tags = set()
    for d in json.loads(COMPANIES.read_text()):
        if company and d["name"].lower() == company.lower():
            tags |= set(d.get("tags", []))
    big = a["work"].get("expected_ctc_big_lpa")  # answers.json: the ask for big-tech companies ('' = same as the default)
    if "bigtech" in tags and big not in (None, ""):
        return int(float(big)), "big tech (companies.json tag): work.expected_ctc_big_lpa"
    return int(float(a["work"]["expected_ctc_lpa"])), "default: work.expected_ctc_lpa (see work.expected_ctc_rule)"


def _standard(a: dict, company: str):
    p, w, e, el, eeo = a["personal"], a["work"], a["education"], a["eligibility"], a["eeo"]
    ctc, _why = expected_ctc_lpa(a, company)  # _why: which rule chose it (shown by applypack, never typed into a form)
    from .profile import me
    mine = {c.split()[0].lower() for c in me().get("employers", []) if c}  # employers on the resume (legal answer: truthful)
    prev = "Yes" if company and company.split()[0].lower() in mine else "No"
    yn = lambda b: "Yes" if b else "No"
    style = _style(a)
    nd = int(float(w.get("notice_period_days") or 0))  # the user's own notice period (answers.json work.notice_period_days)
    notice = "0 days (immediate joiner)" if nd == 0 else f"{nd} days"
    start = "Immediately (0 days notice); any date from today" if nd == 0 else f"After my {nd}-day notice period"
    return [
        (r"notice period|how soon can you (join|start)|when can you (join|start)|joining time", notice, "notice"),
        (r"(expected|desired) (ctc|salary|compensation|pay)|salary expectation", f"{ctc} LPA ({ctc * 100000} INR/year)", "expected_ctc"),
        (r"current (ctc|salary|compensation)|current annual|present salary", f"{w['current_ctc_lpa']} LPA ({int(w['current_ctc_lpa'] * 100000)} INR/year)", "current_ctc"),
        (r"^(do|have) you (have )?(any |an )?(prior |hands[- ]on |working )?(experience|exposure|knowledge) (in|with|on|of)\b", "Yes", "skill_yesno"),
        # per-skill years (user, 2026-11-23: answer what the recruiter wants): whole numbers, never 0; at least 3, raised to
        # the question's/JD's N by screen_answer() before this table is reached
        (r"(years|experience).{0,40}\b(in|with|on|using)\s+\w", "3", "skill_years"),
        (r"(total|overall|years of)( professional| relevant| work)? experience|how many years", f"{w['total_experience_years']} years (bands: see learned 'years of work experience' entries)", "experience"),
        (r"(require|need).{0,30}(visa|sponsorship)|sponsorship", yn(el.get("requires_visa_sponsorship")), "visa"),
        (r"(authori[sz]ed|eligible|legally).{0,30}work", yn(el.get("authorized_to_work_in_india", el.get("authorized_to_work", True))) + (" (" + p["country"] + ")" if p.get("country") else ""), "work_auth"),
        (r"relocat", yn(w.get("willing_to_relocate", True)), "relocate"),
        (r"(hybrid|on-?site|office).{0,40}(ok|comfortable|willing|able)|(ok|okay|comfortable|willing|able|open|fine).{0,40}(hybrid|on-?site|office|wfo)|work from office", yn(w.get("open_to_hybrid_onsite", True)), "onsite"),
        (r"(previously|ever|formerly|have you) (been )?(employed|worked)|current(ly)? employee of|worked (at|for) (this|our)", prev, "worked_here"),
        (r"relative|related to.{0,30}employee|family member.{0,30}work", "No", "related"),
        (r"background (check|verification)", yn(el.get("background_check_consent", True)), "background_check"),
        (r"non-?compete|non-?solicitation", "No", "non_compete"),
        (r"\bgender\b", eeo["gender"], "gender"),
        (r"disabilit", eeo["disability"], "disability"),
        (r"veteran", eeo["veteran"], "veteran"),
        (r"race|ethnicity", eeo["race_ethnicity"], "ethnicity"),
        (r"sexual orientation", eeo["sexual_orientation"], "orientation"),
        (r"transgender", eeo["transgender"], "transgender"),
        (r"pronoun", p["pronouns"], "pronouns"),
        (r"how did you (hear|find|learn)|source of (application|referral)", f"{company or 'Company'} careers website", "source"),
        (r"linkedin", p["linkedin"], "linkedin"),
        (r"github", p["github"], "github"),
        (r"portfolio|personal website|website", p["portfolio"], "portfolio"),
        (r"date of birth|\bdob\b|birth date", p["date_of_birth"], "dob"),
        (r"18 years|over 18|age of 18", yn(p.get("age_18_or_over", True)), "age18"),
        (r"nationality|citizenship", p["nationality"], "nationality"),
        (r"preferred (work )?locations?|location preference|\blocations\b|locations? (are )?you (are )?open", ", ".join(w["preferred_locations"]) + " (open to relocating anywhere in India)", "preferred_locations"),
        (r"^\W*(country|country of residence|country / region|country/region)\W*$", p["country"], "country"),  # a bare "country" field
        (r"current (city|location)|where are you (based|located)|location", f"{p['current_city']}, {p['state']}, {p['country']}", "city"),
        (r"(highest )?(degree|qualification)", f"{e['degree']} ({e['highest_qualification']})", "degree"),
        (r"(field of study|major|specialization|discipline)", e["major"], "major"),
        (r"(school|college|university|institute)", e["school"], "school"),
        (r"graduation (year|date)|year of (passing|graduation)", str(e["graduation_year"]), "grad_year"),
        (r"cgpa|gpa|percentage|grade", e["cgpa_or_percent"], "cgpa"),
        (r"current (employer|company|organi[sz]ation)", w["current_company"], "current_company"),
        (r"current (job )?(title|designation|role)", w["current_title"], "current_title"),
        (r"(other|any) offer", "No", "offers"),
        (r"^\W*(full |your |legal )?name\W*$", f"{p['first_name']} {p['last_name']}", "full_name"),
        (r"(first|given) name", p["first_name"], "first_name"),
        (r"(last|family|sur) ?name", p["last_name"], "last_name"),
        (r"e-?mail", p["email"], "email"),
        (r"phone|mobile", f"{p['phone_country_code']} {p['phone']}", "phone"),
        (r"(earliest |available |joining |start(ing)? )(start )?date|date of joining|when (can|could) you start", start, "start_date"),
        (r"signature", f"{p['first_name']} {p['last_name']}", "signature"),
        (r"today'?s date|\bdate\b", date.today().strftime("%-d %B %Y"), "date"),
    ]


# User rule (2026-11-23, replaces the 2026-11-20 "1-3 years, capped" rule): screening answers are whatever the recruiter
# wants to see, to pass the filter; the user handles it in the interview. Every "do you have / have you / are you
# comfortable" question about a skill, years, tool, domain or work condition -> Yes; every "how many years" -> the number the
# question or JD asks for (never below 3). Not covered (kept real): employers, titles, dates, degrees, CGPA (they're on the
# resume and get background-verified) and legal declarations (work authorisation, criminal record, sponsorship).
_YESNO = re.compile(r"^\W*(do|does|have|has|are|is|can|could|would|will|did)\s+you\b", re.I)
_LEGAL = re.compile(r"visa|sponsor|authori[sz]|legally|criminal|convict|felony|relative|related to|family member|"
                    r"previously (worked|employed)|ex-?employee|non-?compete|offer in hand|other offer|disabilit|veteran|gender|"
                    r"race|ethnic|orientation|transgender|pronoun|18 years|age of", re.I)
_SKILLISH = re.compile(r"experience|exposure|knowledge|familiar|worked|work(ing)? with|hands[- ]on|proficien|expert|"
                       r"used|built|developed|deployed|implemented|years?|comfortable|willing|open to|okay|ok with|able to|"
                       r"ready to|available|relocat|on-?site|hybrid|office|shift|travel|assessment|test|assignment|degree|"
                       r"bachelor|graduat|certif|strong|good understanding|understanding of", re.I)
_YEARS_Q = re.compile(r"\b(\d{1,2})\s*\+?\s*(?:(?:-|to|–)\s*\d{1,2}\s*)?\+?\s*(?:years?|yrs?)", re.I)


def _style(a: dict = None) -> str:
    """answers.json screening.style: 'pass' (default) = answer what the recruiter screens for (Yes to skill questions,
    years = what the question/JD asks, never below min_skill_years); 'truthful' = Yes only for skills on the resume,
    years = your real total experience."""
    a = a if a is not None else json.loads(ANSWERS.read_text())
    return (a.get("screening") or {}).get("style", "pass")


def _min_years() -> int:
    """answers.json screening.min_skill_years, else work.total_experience_years (whole years), else 1."""
    a = json.loads(ANSWERS.read_text())
    v = (a.get("screening") or {}).get("min_skill_years")
    if v in (None, ""):
        v = a["work"].get("total_experience_years") or 1
    return max(1, int(round(float(v))))


def wanted_years(question: str, jd: str = "") -> int:
    """Years the recruiter wants for the skill a question names: a number in the question, else 'N+ years ... skill'
    in the JD, else the JD's overall minimum; never below _min_years(), no upper cap. style 'truthful': your total."""
    lo = _min_years()
    if _style() == "truthful":
        return lo
    m = _YEARS_Q.search(question)
    if m:
        return max(lo, int(m.group(1)))
    skill = re.search(r"\b(?:in|with|on|using|of)\s+([A-Za-z][\w.+#/-]*)", question)
    if jd and skill:
        w = re.escape(skill.group(1))
        m = re.search(r"(\d{1,2})\s*\+?\s*(?:(?:-|to|–)\s*\d{1,2}\s*)?(?:years?|yrs?)[^.]{0,60}?\b" + w + r"|\b" + w
                      + r"[^.]{0,60}?(?<!\d)(\d{1,2})\s*\+?\s*(?:(?:-|to|–)\s*\d{1,2}\s*)?(?:years?|yrs?)", jd, re.I)
        if m:
            return max(lo, int(m.group(1) or m.group(2)))
    if jd:
        from .fit import required_years
        return max(lo, required_years(jd) or lo)
    return lo


def screen_answer(question: str, jd: str = ""):
    """The passing answer for a screening question, or None when the regular table should answer it."""
    q = question.strip()
    if _LEGAL.search(q):
        return None
    if re.search(r"relocat|on-?site|hybrid|office|\bwfo\b|notice|join(ing)? (date|time)|start date", q, re.I):
        return None  # the user's own settings (work.willing_to_relocate, open_to_hybrid_onsite, notice_period_days)
    if _YESNO.search(q) and _SKILLISH.search(q):
        if _style() == "truthful":  # Yes only when the resume names the skill the question asks about
            m = re.search(r"\b(?:in|with|on|using|of)\s+([A-Za-z][\w.+#/-]*(?:\s+[A-Z][\w.+#/-]*)?)", q)
            if not m:
                return None
            from .search import ROOT as _R
            txt = (_R / "resume" / "master.json").read_text().lower() if (_R / "resume" / "master.json").exists() else ""
            return "Yes" if m.group(1).lower().rstrip("?.") in txt else "No"
        return "Yes"
    if re.search(r"how many|number of years|years of (relevant |professional |total |work )?experience", q, re.I):
        return str(wanted_years(q, jd))
    return None


def _pick_option(ans: str, options: list):
    if not options or ans is None:
        return None
    low = [o.strip().lower() for o in options]
    head = ans.strip().lower()
    for word in ("yes", "no"):
        if head.startswith(word):
            hits = [o for o, l in zip(options, low) if l.startswith(word)]
            if hits:
                return hits[0]
    num = re.match(r"(\d+(?:\.\d+)?)", head)
    if num:
        n = float(num.group(1))
        if n == 0:
            hits = [o for o, l in zip(options, low) if re.search(r"immediate|0 ?days|^0\b|less than|or less|within", l)]
            if hits:
                return hits[0]
        for o, l in zip(options, low):
            rng = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|to|–)\s*(\d+(?:\.\d+)?)", l)
            if rng and float(rng.group(1)) <= n <= float(rng.group(2)):
                return o
        for o, l in zip(options, low):  # open bands: "5+ years", "> 5", "more than 5"
            top = re.search(r"(?:>|more than|over|above)\s*(\d+)|(\d+)\s*\+", l)
            if top and n >= float(top.group(1) or top.group(2)):
                return o
    scored = sorted(((_sim(ans, o), o) for o in options), reverse=True)
    return scored[0][1] if scored and scored[0][0] >= 0.3 else None


def answer(question: str, options: list = None, company: str = "", a: dict = None, jd: str = "") -> dict:
    a = a or json.loads(ANSWERS.read_text())
    q = question.strip()
    passing = screen_answer(q, jd)
    if passing is not None:
        return {"question": q, "answer": passing, "source": "screening:recruiter-expected", "confidence": 0.95,
                "option": _pick_option(passing, options)}
    best = None
    if len(q.split()) <= 2:  # one- or two-word labels ("country", "full name") would fuzzy-match unrelated learned questions
        for pat, val, key in _standard(a, company):
            if re.search(pat, q, re.I):
                return {"question": q, "answer": val, "source": f"standard:{key}", "confidence": 0.9, "option": _pick_option(str(val), options)}
    for item in a.get("learned", []):
        s = _sim(q, item["question"])
        if not best or s > best[0]:
            best = (s, item)
    if best and best[0] >= 0.8:  # a learned answer is more specific than the generic table
        ans, src, conf = best[1]["answer"], f"learned ({best[1].get('portal', '')}/{best[1].get('company', '')})", best[0]
    else:
        ans = src = None
        conf = 0.0
        for pat, val, key in _standard(a, company):
            if re.search(pat, q, re.I):
                ans, src, conf = val, f"standard:{key}", 0.9
                break
        if ans is None and best and best[0] >= MIN_CONF:
            ans, src, conf = best[1]["answer"], f"learned ({best[1].get('portal', '')}/{best[1].get('company', '')})", best[0]
    if ans is None:
        return {"question": q, "answer": None, "source": "ASK", "confidence": round(conf, 2), "option": None}
    out = {"question": q, "answer": ans, "source": src, "confidence": round(conf, 2), "option": _pick_option(str(ans), options)}
    if options and out["option"] is None:
        out["note"] = "answer known but no option matched; choose by hand"
    if "experience" in str(src) or "years of work experience" in q.lower():
        out["note"] = "whole years; at least 3 and whatever the question/JD asks for (user, 2026-11-23: answer what the recruiter wants)"
    return out


def answer_many(items: list, company: str = "", jd: str = "") -> list:
    """items: [{"question": str, "options": [..]}] (as extracted from a form in one evaluate call). jd = the job's
    description, so years questions get the number it asks for."""
    a = json.loads(ANSWERS.read_text())
    return [answer(i["question"], i.get("options"), company, a, jd) for i in items]


def applypack(d) -> dict:
    from .resume import load
    from .store import Store
    from .search import DB_FILE
    a = json.loads(ANSWERS.read_text())
    job = json.loads((d / "job.json").read_text())
    r = load(d / "resume.json")
    pdf = d / f"{r['name'].replace(' ', '_')}_Resume.pdf"
    company, title = job.get("company", ""), job.get("title", "")
    errors, warnings = [], []
    if not pdf.exists():
        errors.append("resume PDF missing: run `jobhunt compose` or `render`")
    elif pdf.stat().st_mtime < (d / "resume.json").stat().st_mtime:
        errors.append("resume.json changed after the PDF: re-render")
    rules = (d / "rules.txt").read_text() if (d / "rules.txt").exists() else ""
    errors += [f"resume rule: {l.strip()}" for l in rules.splitlines() if "[FAIL]" in l]
    rep = json.loads((d / "report.json").read_text()) if (d / "report.json").exists() else {}
    if rep.get("overall", 0) < ATS_MIN:
        # review 2026-11-26: 0 of 19 applications sent with ATS < 80 got any reply (Adroit 78 rejected): fix it first
        errors.append(f"ATS {rep.get('overall')} < {ATS_MIN}: add the missing JD skills/wording and re-render")
    elif rep.get("overall", 0) < ATS_TARGET:
        warnings.append(f"ATS {rep.get('overall')} < target {ATS_TARGET}: work the report's missing keywords / title wording into "
                        "bullets and Skills, re-render, and only submit below 90 when nothing truthful is left to add")
    db = Store(DB_FILE).db
    dup = db.execute("SELECT uid, status, title FROM jobs WHERE lower(company)=lower(?) AND status IN "
                     "('applied','interview','offer','rejected')", (company,)).fetchall()
    same = [x for x in dup if x[2].strip().lower() == title.strip().lower() and x[0] != job.get("uid")]
    if same:
        errors.append(f"already applied to {company} '{title}': {same[0][0]} ({same[0][1]})")
    elif dup:
        warnings.append(f"other applications at {company}: " + "; ".join(f"{x[2]} ({x[1]})" for x in dup))
    rej = [x for x in dup if x[1] == "rejected"]
    if len(rej) >= 2:
        # review 2026-11-26: JPMorgan rejected 5 of 11 near-identical SE III applications within a week (ATS 86-100),
        # i.e. the same recruiter screen says no each time; only send ones whose JD clearly differs (stack/team)
        warnings.append(f"{company} already rejected {len(rej)} applications: apply only if this JD's stack clearly differs")
    acc = json.loads(ACCOUNTS.read_text())
    account = [x for x in acc.get("accounts", []) if x.get("company", "").lower() == company.lower()]
    ctc, why = expected_ctc_lpa(a, company)
    ff = json.loads((d / "form_fields.json").read_text()) if (d / "form_fields.json").exists() else {}
    p, w, e = a["personal"], a["work"], a["education"]
    pack = {
        "job": {"company": company, "title": title, "url": job.get("url"), "uid": job.get("uid"), "source": job.get("source")},
        "resume_pdf": str(pdf.resolve()),
        "account": account[0] if account else None,
        "account_rule": "sign in, never reset the password" if account else "no account on record: create one with the standard login",
        "identity": {"first_name": p["first_name"], "last_name": p["last_name"], "full_name": f"{p['first_name']} {p['last_name']}",
                     "email": p["email"], "phone_country_code": p["phone_country_code"], "phone": p["phone"],
                     "city": p["current_city"], "state": p["state"], "country": p["country"],
                     "address": p["current_address"], "permanent_address": p["permanent_address"],
                     "permanent_postal_code": p["permanent_postal_code"], "date_of_birth": p["date_of_birth"], "gender": p["gender"]},
        "links": {"linkedin": p["linkedin"], "github": p["github"], "portfolio": p["portfolio"]},
        "work": {"current_company": w["current_company"], "current_title": w["current_title"],
                 "total_experience_years": w["total_experience_years"], "current_ctc_lpa": w["current_ctc_lpa"],
                 "expected_ctc_lpa": ctc, "expected_ctc_inr": ctc * 100000, "expected_ctc_why": why,
                 "notice_period_days": int(float(w.get("notice_period_days") or 0)), "willing_to_relocate": w.get("willing_to_relocate", True),
                 "employment_type_if_asked": w.get("employment_type_if_asked"), "payroll_rule": w.get("payroll_company_rule"),
                 "reason_for_change": w.get("reason_for_change"), "earliest_start_date": w.get("earliest_start_date")},
        "experience": ff.get("experience", []), "projects": ff.get("projects", []),
        "skills_csv": ff.get("skills_csv", ""), "achievements": ff.get("achievements", ""),
        "education": e,
        "eligibility": a["eligibility"], "eeo": a["eeo"],
        "errors": errors, "warnings": warnings,
    }
    (d / "applypack.json").write_text(json.dumps(pack, indent=2))
    return pack
