from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import List, Optional

# Spellings that refer to the same place. Matching any member matches the whole group.
LOCATION_ALIASES = [
    {"bangalore", "bengaluru", "blr"},
    {"gurgaon", "gurugram", "ggn"},
    {"mumbai", "bombay", "navi mumbai", "thane"},
    {"chennai", "madras"},
    {"kolkata", "calcutta"},
    {"delhi", "new delhi", "ncr", "delhi ncr"},
    {"noida", "greater noida"},
    {"pune"},
    {"hyderabad", "secunderabad"},
    {"ahmedabad"},
    {"remote", "work from home", "wfh", "anywhere"},
    {"united states", "usa", "us"},
    {"united kingdom", "uk", "london"},
]

# A country query also matches its major cities (many boards list only the city).
COUNTRY_CITIES = {
    "india": ["india", "ind", "bangalore", "bengaluru", "hyderabad", "pune", "chennai", "mumbai", "gurgaon",
              "gurugram", "noida", "delhi", "kolkata", "ahmedabad", "kochi", "jaipur", "coimbatore",
              "thiruvananthapuram", "indore", "chandigarh"],
}

ROLE_SYNONYMS = {
    "sde": ["software development engineer", "software engineer", "sde"],
    "swe": ["software engineer", "swe"],
    "software engineer": ["software engineer", "software development engineer", "software developer"],
    "backend": ["backend", "back end", "back-end"],
    "frontend": ["frontend", "front end", "front-end"],
    "fullstack": ["full stack", "fullstack", "full-stack"],
    "full stack": ["full stack", "fullstack", "full-stack"],
    "ml engineer": ["machine learning engineer", "ml engineer", "ai engineer"],
    "data engineer": ["data engineer"],
    "data scientist": ["data scientist", "applied scientist"],
    "devops": ["devops", "dev ops", "site reliability", "sre", "platform engineer", "cloud engineer", "infrastructure engineer"],
    "software developer": ["software developer", "software development engineer", "software engineer"],
    "software development engineer": ["software development engineer", "software engineer", "sde"],
    "java developer": ["java developer", "java engineer", "java backend"],
    "backend developer": ["backend", "back end", "back-end"],
    "sre": ["site reliability", "sre"],
    "qa": ["qa", "quality assurance", "sdet", "test engineer"],
    "product manager": ["product manager"],
}

LEVEL_EXCLUDES = {
    "intern": ["senior", "sr", "staff", "principal", "lead", "manager", "director", "head", "vp", "architect", "ii", "iii"],
    "entry": ["senior", "sr", "staff", "principal", "lead", "manager", "director", "head", "vp", "architect",
              "intern", "internship", "iii", "iv"],
    "mid": ["staff", "principal", "director", "head", "vp", "intern", "internship", "distinguished"],
    "senior": ["intern", "internship", "junior", "jr", "graduate", "new grad", "trainee", "apprentice"],
}


def _word_re(phrase: str) -> re.Pattern:
    return re.compile(r"(?<![a-z0-9])" + re.escape(phrase.lower()) + r"(?![a-z0-9])")


def split_terms(s: Optional[str]) -> List[str]:
    return [t.strip().lower() for t in re.split(r"[,|]", s or "") if t.strip()]


def expand_roles(role: str) -> List[str]:
    out: List[str] = []
    for term in split_terms(role):
        for p in ROLE_SYNONYMS.get(term, [term]):
            if p not in out:
                out.append(p)
    return out


def expand_locations(location: str) -> List[str]:
    out = set()
    for term in split_terms(location):
        out.add(term)
        out.update(COUNTRY_CITIES.get(term, []))
        for group in LOCATION_ALIASES:
            if term in group:
                out.update(group)
    return sorted(out)


def parse_since(s: Optional[str]) -> Optional[timedelta]:
    if not s:
        return None
    m = re.fullmatch(r"(\d+)\s*([hdw])", s.strip().lower())
    if not m:
        raise ValueError(f"bad --since {s!r}; use e.g. 6h, 2d, 1w")
    n, unit = int(m.group(1)), m.group(2)
    return {"h": timedelta(hours=n), "d": timedelta(days=n), "w": timedelta(weeks=n)}[unit]


class JobFilter:
    def __init__(self, role="", location="", since=None, level="", exclude="", include_undated=False):
        self.role_res = [_word_re(p) for p in expand_roles(role)]
        self.loc_res = [_word_re(p) for p in expand_locations(location)]
        self.excl_res = [_word_re(p) for p in split_terms(exclude) + LEVEL_EXCLUDES.get(level, [])]
        self.since = parse_since(since)
        self.include_undated = include_undated

    def cutoff(self) -> Optional[datetime]:
        """Oldest posting date that can match (whole-day granularity), or None if no --since."""
        if not self.since:
            return None
        return (datetime.now(timezone.utc) - self.since).replace(hour=0, minute=0, second=0, microsecond=0)

    def match(self, job) -> bool:
        title = job.title.lower()
        if self.role_res and not any(r.search(title) for r in self.role_res):
            return False
        if self.excl_res and any(r.search(title) for r in self.excl_res):
            return False
        if self.loc_res:
            loc = job.location.lower() + (" remote" if job.remote else "")
            if not any(r.search(loc) for r in self.loc_res):
                return False
        if self.since:
            cutoff = datetime.now(timezone.utc) - self.since
            when = job.posted_at
            if when is None:
                return self.include_undated
            if job.date_precision == "day":  # day-granular dates: compare whole days
                cutoff = cutoff.replace(hour=0, minute=0, second=0, microsecond=0)
            if when < cutoff:
                return False
        return True
