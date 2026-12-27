"""Eightfold "PCS" career sites (Microsoft's apply.careers.microsoft.com and others): /api/pcsx search, newest-first
with sort_by=timestamp, 10 per page. Config: host, domain (the tenant, e.g. microsoft.com), location (search text)."""
import time
from datetime import datetime, timezone
from urllib.parse import quote

from .base import Source, register, html_to_text
from ..http import HttpError, get_json
from ..models import Job

PAGE = 10


@register
class Eightfold(Source):
    name = "eightfold"
    url_patterns = [r"(?P<host>[\w.-]+)/careers(?:/[\w/-]*)?\?(?:.*&)?domain=(?P<domain>[\w.-]+)",
                    r"(?P<host>apply\.careers\.microsoft\.com)"]
    supports_keyword = True
    date_sorted = True

    job_url_patterns = [r"(?P<host>[\w.-]+)/careers/job/(?P<id>\d+)"]

    @staticmethod
    def _cfg(company):
        c = company.config
        host = c.get("host", "apply.careers.microsoft.com")
        return host, c.get("domain") or (host.split(".", 1)[1].replace("careers.", "") if host.count(".") > 1 else host)

    def describe(self, company, job_id, url=""):
        host, domain = self._cfg(company)
        j = get_json(f"https://{host}/api/pcsx/position_details?position_id={job_id}&domain={domain}&hl=en",
                     timeout=30).get("data") or {}
        return f"{j.get('name', '')}\n{'; '.join(j.get('locations') or [])}\n\n{html_to_text(j.get('jobDescription', ''))}"

    def fetch(self, company, keyword="", since=None):
        host, domain = self._cfg(company)
        loc = quote(company.config.get("location", "India"))
        max_pages = company.config.get("max_pages", 40 if since else 10)
        jobs = []
        for page in range(max_pages):
            url = (f"https://{host}/api/pcsx/search?domain={domain}&query={quote(keyword)}&location={loc}"
                   f"&start={page * PAGE}&sort_by=timestamp")
            if page:
                time.sleep(0.8)  # pages are fixed at 10 and the API rate-limits (429) bursts
            try:
                data = get_json(url, timeout=30).get("data") or {}
            except HttpError as e:
                if jobs and "429" in str(e):  # keep what we have rather than lose the whole company
                    break
                raise
            positions = data.get("positions") or []
            for p in positions:
                ts = p.get("postedTs") or p.get("creationTs")
                jobs.append(Job(
                    source=self.name, company=company.name, external_id=str(p["id"]),
                    title=p.get("name", ""), location="; ".join(p.get("locations") or []),
                    url=f"https://{host}{p.get('positionUrl') or '/careers/job/' + str(p['id'])}",
                    posted_at=datetime.fromtimestamp(ts, tz=timezone.utc) if ts else None,
                    remote=p.get("workLocationOption") == "remote",
                    department=p.get("department", ""),
                ))
            if not positions or (page + 1) * PAGE >= data.get("count", 0):
                break
            if since and jobs[-1].posted_at and jobs[-1].posted_at < since:
                break
        return jobs
