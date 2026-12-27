from .base import Source, register, parse_iso, html_to_text
from ..http import get_json
from ..models import Job


@register
class Greenhouse(Source):
    name = "greenhouse"
    url_patterns = [r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board\?for=)?(?P<token>[\w-]+)",
                    r"boards-api\.greenhouse\.io/v1/boards/(?P<token>[\w-]+)"]

    job_url_patterns = [r"greenhouse\.io/(?P<token>[\w-]+)/jobs/(?P<id>\d+)"]

    def describe(self, company, job_id, url=""):
        j = get_json(f"https://boards-api.greenhouse.io/v1/boards/{company.config['token']}/jobs/{job_id}")
        return f"{j.get('title', '')}\n{(j.get('location') or {}).get('name', '')}\n\n{html_to_text(j.get('content', ''))}"

    def fetch(self, company, keyword="", since=None):
        token = company.config["token"]
        data = get_json(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs")
        jobs = []
        for j in data.get("jobs", []):
            loc = (j.get("location") or {}).get("name", "")
            jobs.append(Job(
                source=self.name, company=company.name, external_id=str(j["id"]),
                title=j.get("title", ""), location=loc, url=j.get("absolute_url", ""),
                posted_at=parse_iso(j.get("first_published") or j.get("updated_at")),
                remote="remote" in loc.lower(),
                apply_url=f"https://job-boards.greenhouse.io/{token}/jobs/{j['id']}",
            ))
        return jobs
