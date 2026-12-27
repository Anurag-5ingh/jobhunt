import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from .base import Source, register, days_ago, html_to_text
from ..http import get_json, post_json
from ..models import Job

PAGE_WORKERS = 5


def parse_posted_on(text: str):
    t = (text or "").lower()
    if "today" in t:
        return days_ago(0)
    if "yesterday" in t:
        return days_ago(1)
    m = re.search(r"(\d+)\+?\s*days?", t)
    return days_ago(int(m.group(1))) if m else None


@register
class Workday(Source):
    name = "workday"
    url_patterns = [r"https?://(?P<host>(?P<tenant>[\w-]+)\.wd\d+\.myworkdayjobs\.com)/(?:[a-z]{2}-[A-Z]{2}/)?(?P<site>[\w-]+)"]
    supports_keyword = True

    job_url_patterns = [r"https?://(?P<host>(?P<tenant>[\w-]+)\.wd\d+\.myworkdayjobs\.com)/(?:[a-z]{2}-[A-Z]{2}/)?(?P<site>[\w-]+)(?P<id>/job/[^?#]+)"]

    def describe(self, company, job_id, url=""):
        c = company.config
        path = job_id if job_id.startswith("/job/") else re.sub(r"^.*?(/job/[^?#]+).*$", r"\1", url)
        info = get_json(f"https://{c['host']}/wday/cxs/{c['tenant']}/{c['site']}{path}").get("jobPostingInfo", {})
        return f"{info.get('title', '')}\n{info.get('location', '')}\n\n{html_to_text(info.get('jobDescription', ''))}"

    def fetch(self, company, keyword="", since=None):
        # The default (no-keyword) order is NOT by date (fresh jobs can sit ~150 deep), so we
        # can't stop early; instead fetch pages in parallel once the first page gives the total.
        c = company.config
        host, tenant, site = c["host"], c["tenant"], c["site"]
        api = f"https://{host}/wday/cxs/{tenant}/{site}/jobs"
        max_pages = c.get("max_pages", 15)

        def page(offset):
            return post_json(api, {"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": keyword})

        first = page(0)
        total = min(first.get("total", 0), max_pages * 20)  # Workday only returns total on page 1
        pages = [first]
        with ThreadPoolExecutor(PAGE_WORKERS) as ex:
            pages += list(ex.map(page, range(20, total, 20)))
        jobs = []
        for data in pages:
            for j in data.get("jobPostings", []):
                path = j.get("externalPath", "")
                jobs.append(Job(
                    source=self.name, company=company.name, external_id=path.rsplit("_", 1)[-1] or path,
                    title=j.get("title", ""), location=j.get("locationsText", ""),
                    url=f"https://{host}/{site}{path}",
                    posted_at=parse_posted_on(j.get("postedOn", "")), date_precision="day",
                    remote="remote" in (j.get("remoteType") or j.get("locationsText", "")).lower(),
                ))
        return jobs
