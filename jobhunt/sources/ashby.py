from .base import Source, register, parse_iso
from ..http import get_json
from ..models import Job


@register
class Ashby(Source):
    name = "ashby"
    url_patterns = [r"jobs\.ashbyhq\.com/(?P<token>[\w.%-]+)"]

    job_url_patterns = [r"jobs\.ashbyhq\.com/(?P<token>[\w.%-]+)/(?P<id>[0-9a-f-]{36})"]

    def describe(self, company, job_id, url=""):
        data = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{company.config['token']}")
        for j in data.get("jobs", []):
            if j["id"] == job_id:
                return f"{j.get('title', '')}\n{j.get('location', '')}\n\n{j.get('descriptionPlain', '')}"
        raise LookupError(f"ashby job {job_id} not found (closed?)")

    def fetch(self, company, keyword="", since=None):
        token = company.config["token"]
        data = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{token}")
        jobs = []
        for j in data.get("jobs", []):
            if j.get("isListed") is False:
                continue
            locs = [j.get("location") or ""] + [s.get("location", "") for s in j.get("secondaryLocations") or []]
            jobs.append(Job(
                source=self.name, company=company.name, external_id=j["id"],
                title=j.get("title", ""), location="; ".join(l for l in locs if l),
                url=j.get("jobUrl", ""), apply_url=j.get("applyUrl", ""),
                posted_at=parse_iso(j.get("publishedAt")),
                remote=bool(j.get("isRemote")) or j.get("workplaceType") == "Remote",
                department=j.get("department") or "",
            ))
        return jobs
