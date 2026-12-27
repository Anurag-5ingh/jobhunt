"""Google Careers: no public API; result and job pages embed their data as AF_initDataCallback({key: 'ds:N', data: [...]}).
Search (sort_by=date) is newest-first, 20 per page; a job row is [id, title, apply_url, [_, responsibilities],
[_, qualifications], _, _, team, locale, [[location, ...], ...], [_, about], ..., [posted_epoch, nanos], ...]."""
import json
import re
import urllib.request
from datetime import datetime, timezone
from urllib.parse import quote

from .base import Source, register, html_to_text
from ..http import UA, HttpError
from ..models import Job

BASE = "https://www.google.com/about/careers/applications/jobs/results"


def _data(url: str, key: str, retries: int = 2):
    last = None
    for _ in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
            with urllib.request.urlopen(req, timeout=40) as r:
                h = r.read().decode()
            i = h.find(f"AF_initDataCallback({{key: '{key}'")
            m = re.search(r"data:(\[.*?\]), sideChannel", h[i:], re.S) if i >= 0 else None
            if m:
                return json.loads(m.group(1))
            last = f"no {key} data"
        except Exception as e:
            last = e
    raise HttpError(f"GET {url}: {last}")


def _slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


@register
class Google(Source):
    name = "google"
    url_patterns = [r"google\.com/about/careers/applications/jobs/results/?\?(?:.*&)?location=(?P<location>[\w%+-]+)"]
    supports_keyword = True
    date_sorted = True

    job_url_patterns = [r"google\.com/about/careers/applications/jobs/results/(?P<id>\d+)"]

    def describe(self, company, job_id, url=""):
        j = _data(f"{BASE}/{job_id}", "ds:0")[0]
        locs = "; ".join(l[0] for l in j[9] or [])
        parts = [j[10] and j[10][1], j[3] and j[3][1], j[4] and j[4][1]]
        return f"{j[1]}\n{locs}\n\n" + "\n\n".join(html_to_text(p) for p in parts if p)

    def fetch(self, company, keyword="", since=None):
        loc = company.config.get("location", "India")
        max_pages = company.config.get("max_pages", 20 if since else 10)
        jobs = []
        for page in range(1, max_pages + 1):
            url = f"{BASE}?location={quote(loc)}&sort_by=date&page={page}"
            if keyword:
                url += f"&q={quote(keyword)}"
            d = _data(url, "ds:1")
            rows, total = d[0] or [], d[2] if len(d) > 2 and isinstance(d[2], int) else 0
            for j in rows:
                ts = (j[12] or [None])[0] if len(j) > 12 else None
                jobs.append(Job(
                    source=self.name, company=company.name, external_id=str(j[0]),
                    title=j[1], location="; ".join(l[0] for l in j[9] or []),
                    url=f"{BASE}/{j[0]}-{_slug(j[1])}",
                    posted_at=datetime.fromtimestamp(ts, tz=timezone.utc) if ts else None,
                    department=j[7] or "",
                ))
            if not rows or page * 20 >= (total or 0):
                break
            if since and jobs[-1].posted_at and jobs[-1].posted_at < since:
                break
        return jobs
