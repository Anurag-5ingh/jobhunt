"""amazon.jobs public search JSON (roughly newest-first with sort=recent). Listings carry the full description."""
import re
from datetime import datetime, timezone
from urllib.parse import quote

from .base import Source, register, html_to_text
from ..http import get_json
from ..models import Job

SEARCH = "https://www.amazon.jobs/en/search.json"
PAGE = 100


def _date(s):  # "November  9, 2026"
    try:
        return datetime.strptime(" ".join((s or "").split()), "%B %d, %Y").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _text(j) -> str:
    parts = [("", j.get("description")), ("Basic Qualifications", j.get("basic_qualifications")),
             ("Preferred Qualifications", j.get("preferred_qualifications"))]
    body = "\n\n".join(f"{h}\n{html_to_text(t)}" if h else html_to_text(t) for h, t in parts if t)
    return f"{j.get('title', '')}\n{j.get('normalized_location', '')}\n\n{body}"


@register
class Amazon(Source):
    name = "amazon"
    url_patterns = [r"amazon\.jobs/(?:\w+/)?search\?(?:.*&)?(?:normalized_)?country(?:_code)?(?:\[\]|%5B%5D)?=(?P<country>[A-Z]{3})"]
    supports_keyword = True
    date_sorted = True

    job_url_patterns = [r"amazon\.jobs/(?:\w+/)?jobs/(?P<id>\d+)"]

    def describe(self, company, job_id, url=""):
        # no single-job JSON endpoint (it returns 406); a search for the requisition id finds it
        data = get_json(f"{SEARCH}?base_query={job_id}&result_limit=10")
        for j in data.get("jobs", []):
            if str(j.get("id_icims")) == str(job_id):
                return _text(j)
        return ""

    def fetch(self, company, keyword="", since=None):
        country = company.config.get("country", "IND")
        max_pages = company.config.get("max_pages", 20 if since else 5)
        jobs = []
        for page in range(max_pages):
            url = f"{SEARCH}?normalized_country_code[]={country}&sort=recent&result_limit={PAGE}&offset={page * PAGE}"
            if keyword:
                url += f"&base_query={quote(keyword)}"
            data = get_json(url)
            start = len(jobs)
            for j in data.get("jobs", []):
                jobs.append(Job(
                    source=self.name, company=company.name, external_id=str(j["id_icims"]),
                    title=j.get("title", ""), location=j.get("normalized_location") or j.get("location", ""),
                    url="https://www.amazon.jobs" + j.get("job_path", f"/en/jobs/{j['id_icims']}"),
                    posted_at=_date(j.get("posted_date")), date_precision="day",
                    remote=bool(re.search(r"virtual|remote", j.get("location") or "", re.I)),
                    department=j.get("job_category", ""), apply_url=j.get("url_next_step", ""),
                ))
            if (page + 1) * PAGE >= data.get("hits", 0) or not data.get("jobs"):
                break
            # sort=recent follows update time, so posting dates are only roughly ordered: stop once a whole page is old
            if since and all(j.posted_at and j.posted_at < since for j in jobs[start:]):
                break
        return jobs
