from __future__ import annotations

import html
import re
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Type

from ..models import Company, Job

REGISTRY: Dict[str, Type["Source"]] = {}


def register(cls: Type["Source"]) -> Type["Source"]:
    REGISTRY[cls.name] = cls
    return cls


class Source:
    """Adapter for one ATS. Subclass, set `name`, implement `fetch`, decorate with @register.

    Optional:
      - `url_patterns`: regexes with named groups; `from_url` turns a careers URL into a Company config.
      - `supports_keyword`: True if `fetch` narrows results server-side using `keyword`.
      - `date_sorted`: True if the unfiltered feed is newest-first; `fetch(since=...)` then stops
        paging once postings are older than `since`, which is far faster for "recent jobs" searches.
    """
    name: str = ""
    url_patterns: List[str] = []
    supports_keyword: bool = False
    date_sorted: bool = False

    job_url_patterns: List[str] = []  # like url_patterns, plus an `id` group for a single posting

    def fetch(self, company: Company, keyword: str = "", since: Optional[datetime] = None) -> List[Job]:
        raise NotImplementedError

    def describe(self, company: Company, job_id: str, url: str = "") -> str:
        """Full plain-text job description for one posting."""
        raise NotImplementedError

    @classmethod
    def job_from_url(cls, url: str) -> Optional[dict]:
        for pat in cls.job_url_patterns:
            m = re.search(pat, url)
            if m:
                return {"source": cls.name, **{k: v for k, v in m.groupdict().items() if v}}
        return None

    @classmethod
    def from_url(cls, url: str) -> Optional[dict]:
        for pat in cls.url_patterns:
            m = re.search(pat, url)
            if m:
                return {"source": cls.name, **{k: v for k, v in m.groupdict().items() if v}}
        return None


def html_to_text(s: str) -> str:
    s = html.unescape(s or "")
    if "&lt;" in s or "&amp;" in s:  # some APIs double-escape
        s = html.unescape(s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</h\d>", "\n", s)
    s = re.sub(r"(?i)<li[^>]*>", "\n- ", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"[ \t\xa0]+", " ", s)
    return re.sub(r"\n\s*\n+", "\n\n", s).strip()


def parse_iso(s) -> Optional[datetime]:
    if not s:
        return None
    if isinstance(s, (int, float)):  # epoch millis
        return datetime.fromtimestamp(s / 1000, tz=timezone.utc)
    s = str(s).strip().replace("Z", "+00:00")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        s += "T00:00:00+00:00"
    s = re.sub(r"\.(\d{6})\d+", r".\1", s)  # trim >6 fractional digits for py3.9
    s = re.sub(r"\.(\d{1,5})(?=[+-]|$)", lambda m: "." + m.group(1).ljust(6, "0"), s)
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def days_ago(n: int) -> datetime:
    now = datetime.now(timezone.utc)
    return (now - timedelta(days=n)).replace(hour=0, minute=0, second=0, microsecond=0)
