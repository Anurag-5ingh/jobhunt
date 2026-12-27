"""Experience-fit check: read each matched job's description, extract the minimum years required,
drop jobs above the user's limit and rank the preferred band first."""
from __future__ import annotations

import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from typing import List, Optional

from .search import ROOT
from .sources import REGISTRY

JD_CACHE = ROOT / "data" / "jd_cache"

_RANGE = r"(?<![\d.])(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:(?:years?|yrs?)\s*)?(?:-|–|to)\s*\d{1,2}(?:\.\d)?\s*\+?\s*(?:years?|yrs?)"
# "2.5+ years" is 2 (Sabre 2026-12-04 was read as 5+): decimals are part of the number, floored.
_PLUS = r"(?<![\d.])(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)"
_SENIOR = re.compile(r"\b(senior|sr)\b", re.I)
# callback review 2026-11-23: Deutsche Bank "Sr. Engineer" was "Corporate Title: Vice President" (8+ yrs) with no
# years stated. Bank/consulting corporate titles above associate are too senior even when the JD gives no years.
_CORP_SENIOR = re.compile(r"corporate title\s*:?\s*(?:assistant vice president|vice president|avp|vp|director|managing director)\b"
                          r"|\b(?:assistant )?vice president expectations\b", re.I)  # Barclays JDs (2026-11-27)
_TITLE_SENIOR = re.compile(r"\b(?:avp|vp|vice president|director)\b", re.I)
# Pure infra/ops titles (SRE, cloud/infrastructure engineer): the user's record is backend development, so these
# rank last in their tier (BookMyShow SRE + Centiro cloud rejections, 2026-11-23). DevOps mixed with backend is fine.
_INFRA_ONLY = re.compile(r"\b(site reliability|sre|cloud engineer|cloud infrastructure|infrastructure engineer|cloud operations"
                         r"|devops engineer|network engineer|systems? engineer|linux)\b", re.I)
_DEV_WORDS = re.compile(r"\b(software|developer|backend|back end|full ?stack|sde|java|node|python|application)\b", re.I)
_EXP_WORDS = re.compile(r"experience|exp\b|expertise|background|working|hands-on|industry", re.I)
# user rule (2026-11-21, stricter than 2026-11-18): only jobs whose role text names Java/JavaScript/TypeScript/Python
# and no other language, or names no language at all. "Java or Go" is dropped too. DevOps is fine.
_OTHER_LANG = re.compile(r"c\+\+|\bc#|\.net\b|\bgolang\b|\bembedded (?:systems?|software|c\b|linux|firmware|engineer|development|devices?|programming)|\bfirmware\b|\bverilog\b|\brtos\b"
                         r"|\bkernel\b|\bdevice drivers?\b|\b(?:in|with|using) (?:c|go)\b|\b(?:c|go) (?:programming|developer)\b"
                         r"|\b(?:scala|kotlin|ruby|php|perl|elixir|erlang|haskell|clojure|objective-c)\b", re.I)
# Short or ordinary words only count in their language spelling ("Go," / "Java, Go and Rust", not "go ahead").
_OTHER_LANG_CASED = re.compile(r"(?<![.!?]\s)\bGo\b(?!\s+(?:to|ahead|live|beyond|above|through|further|over)\b)"
                               r"|\bRust\b|\bSwift\b|\bDart\b|\bC\b(?=\s*[,/)]|\s+(?:and|or)\s)")
# Callback review 2026-12-02: large MNCs/banks rejected 24 of 80 applications (0 positives) within 3-6 days, mostly
# roles asking 3+ years; other companies rejected 8 of 132.
# Used by `review` (company-type table). Ranking by it was reverted the same day: the user had Amazon SDE II interviews
# at ~2.2 yrs (Mar + Oct 2026), so required years is not the proven cause.
HIGH_VOLUME = re.compile(r"\b(?:jpmorgan|jp morgan|chase|microsoft|amazon|aws\b|google|meta\b|apple|citi|deutsche|salesforce"
                         r"|gartner|optum|unitedhealth|factset|autodesk|ericsson|medtronic|roche|bny|barclays|natwest|fidelity"
                         r"|cisco|mastercard|visa\b|wells fargo|goldman|morgan stanley|hsbc|oracle|thermo ?fisher|tsys"
                         r"|global payments|hartford|honeywell|nielseniq|adobe|walmart|intuit|ibm|accenture|deloitte|ey\b"
                         r"|ernst|kpmg|pwc|lowe|jll|vanguard|fanatics|phonepe|nvidia|qualcomm|intel\b|sap\b|ubs\b)", re.I)


def high_volume(company: str) -> bool:
    """Large MNC/bank whose first screen gets hundreds of applicants (callback review 2026-12-02)."""
    return bool(HIGH_VOLUME.search(company or ""))


LANG_SKILLS_BLOCKED = {"Go", "C++", "C#", "C", "Kotlin", "Scala", "Rust", "Ruby", "PHP", "Swift", ".NET"}


def _prefs() -> dict:
    import json
    p = ROOT / "data" / "preferences.json"
    return json.loads(p.read_text()) if p.exists() else {}


def _flag(name: str, default: bool = True) -> bool:
    """Software-only filters switched by data/preferences.json (the 'software' field pack turns them on;
    'generic' turns them off): language_filter, infra_last, senior_title_filter."""
    return bool(_prefs().get(name, default))


def required_years(text: str, need_context: bool = True) -> Optional[int]:
    """Largest 'minimum years' among phrases that talk about experience; None if not stated.

    "3-5 years" -> 3, "4to8yrs" -> 4, "5+ years of Java" -> 5. In JD text, mentions far from
    experience-ish words (e.g. "a 20 year old company") are ignored; titles pass need_context=False.
    """
    found = []

    def take(m):
        n = int(float(m.group(1)))
        window = text[max(0, m.start() - 80): m.end() + 80]
        if n <= 15 and (not need_context or _EXP_WORDS.search(window)):
            found.append(n)
        return " " * len(m.group(0))  # blank it so "3-5 years" isn't re-read as "5 years"

    rest = re.sub(_RANGE, take, text, flags=re.I)
    re.sub(_PLUS, take, rest, flags=re.I)
    return max(found) if found else None


def language_ok(title: str, jd: str) -> bool:
    """False when the title or the role part of the JD names any language/domain outside Java/JS/TS/Python
    (C/C++, C#, Go, Rust, embedded...), even as an option ("Java or Go"). A JD naming no language passes."""
    if not _flag("language_filter"):
        return True
    from .ats import trim_jd
    text = f"{title}\n{trim_jd(jd)}"
    return not (_OTHER_LANG.search(text) or _OTHER_LANG_CASED.search(text))


def seniority_ok(title: str, jd: str) -> bool:
    """False for VP/AVP/Director corporate titles (title or JD header), which mean 6-12+ years whatever the JD says."""
    if not _flag("senior_title_filter"):
        return True
    return not (_TITLE_SENIOR.search(title) or _CORP_SENIOR.search(jd[:3000]))


def infra_only(title: str) -> bool:
    """Ops/infra title with no development word: ranks after development roles."""
    if not _flag("infra_last"):
        return False
    return bool(_INFRA_ONLY.search(title)) and not _DEV_WORDS.search(title)


def _cached_jd(job, company_cfgs: dict) -> str:
    JD_CACHE.mkdir(parents=True, exist_ok=True)
    path = JD_CACHE / (hashlib.sha1(job.uid.encode()).hexdigest()[:16] + ".txt")
    if path.exists():
        return path.read_text()
    from .models import Company
    cfg = company_cfgs.get((job.company, job.source))
    if not cfg:
        return ""
    try:
        text = REGISTRY[job.source]().describe(Company.from_dict(dict(cfg)), job.external_id, job.url)
    except Exception:
        return ""
    path.write_text(text)
    return text


def apply(matches: List[tuple], company_cfgs: dict, max_years: int, preferred: List[int], workers: int = 12):
    """matches: [(job, status)]. Sets job.req_years; returns (kept, dropped_count) with kept sorted by fit band
    (stable, so earlier location/recency ordering is preserved within a band)."""
    def years(m):
        job = m[0]
        y = required_years(job.title, need_context=False)
        if y is None:
            y = required_years(_cached_jd(job, company_cfgs))
        job.req_years = y
        return m

    with ThreadPoolExecutor(workers) as ex:
        matches = list(ex.map(years, matches))
    kept = [m for m in matches if (m[0].req_years is None or m[0].req_years <= max_years)
            and language_ok(m[0].title, _cached_jd(m[0], company_cfgs))
            and seniority_ok(m[0].title, _cached_jd(m[0], company_cfgs))]

    def band(m):  # 0 = preferred years, 1 = not stated, 2 = below preferred, 3 = "Senior" (no years) or infra-only title
        y = m[0].req_years
        if (y is None and _SENIOR.search(m[0].title)) or infra_only(m[0].title):
            return 3
        return 0 if y in preferred else 1 if y is None else 2
    return kept, len(matches) - len(kept), band
