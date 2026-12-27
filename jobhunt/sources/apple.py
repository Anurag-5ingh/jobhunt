"""jobs.apple.com: no public API (its /api/v1 needs a session), but every search and details page embeds its data as
`window.__staticRouterHydrationData = JSON.parse("...")`. Search is newest-first, 20 per page."""
import json
import re
import urllib.request
from urllib.parse import quote

from .base import Source, register, parse_iso
from ..http import UA, HttpError
from ..models import Job

BASE = "https://jobs.apple.com/en-in"
_HYD = re.compile(r'window\.__staticRouterHydrationData\s*=\s*JSON\.parse\((".*?")\);', re.S)


def _hydration(url: str, retries: int = 2) -> dict:
    last = None
    for _ in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40) as r:
                m = _HYD.search(r.read().decode())
            if m:
                return json.loads(json.loads(m.group(1)))["loaderData"]
            last = "no hydration data"
        except Exception as e:  # pages are slow at times; retry
            last = e
    raise HttpError(f"GET {url}: {last}")


@register
class Apple(Source):
    name = "apple"
    url_patterns = [r"jobs\.apple\.com/(?:[\w-]+/)?search\?(?:.*&)?location=(?P<location>[\w-]+)"]
    supports_keyword = True
    date_sorted = True

    job_url_patterns = [r"jobs\.apple\.com/(?:[\w-]+/)?details/(?P<id>[\w-]+)"]

    def describe(self, company, job_id, url=""):
        j = _hydration(f"{BASE}/details/{job_id}/x")["jobDetails"]["jobsData"]
        locs = ", ".join(l.get("name", "") for l in j.get("locations") or [])
        parts = [("", j.get("jobSummary")), ("Description", j.get("description")),
                 ("Minimum Qualifications", j.get("minimumQualifications")),
                 ("Preferred Qualifications", j.get("preferredQualifications"))]
        body = "\n\n".join(f"{h}\n{t}" if h else t for h, t in parts if t)
        return f"{j.get('postingTitle', '')}\n{locs}\n\n{body}"

    def fetch(self, company, keyword="", since=None):
        loc = company.config.get("location", "india-INDC")
        max_pages = company.config.get("max_pages", 25 if since else 10)
        jobs = []
        for page in range(1, max_pages + 1):
            url = f"{BASE}/search?location={loc}&sort=newest&page={page}"
            if keyword:
                url += f"&search={quote(keyword)}"
            data = _hydration(url)["search"]
            results = data.get("searchResults") or []
            for j in results:
                places = j.get("locations") or []
                where = "; ".join(", ".join(x for x in (p.get("city"), p.get("stateProvince"), p.get("countryName")) if x)
                                  or p.get("name", "") for p in places)
                jobs.append(Job(
                    source=self.name, company=company.name, external_id=j["positionId"],
                    title=j.get("postingTitle", ""), location=where,
                    url=f"{BASE}/details/{j['positionId']}/{j.get('transformedPostingTitle', '')}",
                    posted_at=parse_iso(j.get("postDateInGMT")),
                    remote=j.get("homeOffice") in (True, "True"),
                    department=(j.get("team") or {}).get("teamName", "") if isinstance(j.get("team"), dict) else "",
                ))
            if not results or page * 20 >= data.get("totalRecords", 0):
                break
            if since and jobs[-1].posted_at and jobs[-1].posted_at < since:
                break
        return jobs
