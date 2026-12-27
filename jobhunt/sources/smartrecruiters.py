from urllib.parse import quote

from .base import Source, register, parse_iso, html_to_text
from ..http import get_json
from ..models import Job


@register
class SmartRecruiters(Source):
    name = "smartrecruiters"
    url_patterns = [r"(?:jobs|careers)\.smartrecruiters\.com/(?P<token>[\w-]+)"]
    supports_keyword = True
    date_sorted = True

    job_url_patterns = [r"jobs\.smartrecruiters\.com/(?P<token>[\w-]+)/(?P<id>\d+)"]

    def describe(self, company, job_id, url=""):
        j = get_json(f"https://api.smartrecruiters.com/v1/companies/{company.config['token']}/postings/{job_id}")
        sec = ((j.get("jobAd") or {}).get("sections") or {})
        body = "\n\n".join(html_to_text((sec.get(k) or {}).get("text", ""))
                           for k in ("jobDescription", "qualifications", "additionalInformation"))
        return f"{j.get('name', '')}\n{(j.get('location') or {}).get('fullLocation', '')}\n\n{body}"

    def fetch(self, company, keyword="", since=None):
        token = company.config["token"]
        max_pages = company.config.get("max_pages", 50 if since else 10)
        jobs, offset = [], 0
        for _ in range(max_pages):
            url = f"https://api.smartrecruiters.com/v1/companies/{token}/postings?limit=100&offset={offset}"
            if keyword:
                url += f"&q={quote(keyword)}"
            data = get_json(url)
            for j in data.get("content", []):
                loc = j.get("location") or {}
                jobs.append(Job(
                    source=self.name, company=company.name, external_id=j["id"],
                    title=j.get("name", ""), location=loc.get("fullLocation", ""),
                    url=f"https://jobs.smartrecruiters.com/{token}/{j['id']}",
                    posted_at=parse_iso(j.get("releasedDate")),
                    remote=bool(loc.get("remote")),
                    department=(j.get("department") or {}).get("label", ""),
                ))
            offset += 100
            if since and jobs and jobs[-1].posted_at and jobs[-1].posted_at < since:
                break
            if offset >= data.get("totalFound", 0):
                break
        return jobs
