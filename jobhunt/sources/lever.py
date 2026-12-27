from .base import Source, html_to_text, register, parse_iso
from ..http import get_json
from ..models import Job


@register
class Lever(Source):
    name = "lever"
    url_patterns = [r"jobs\.(?:eu\.)?lever\.co/(?P<token>[\w.-]+)"]

    job_url_patterns = [r"jobs\.(?:eu\.)?lever\.co/(?P<token>[\w.-]+)/(?P<id>[0-9a-f-]{36})"]

    def describe(self, company, job_id, url=""):
        host = "api.eu.lever.co" if company.config.get("region") == "eu" else "api.lever.co"
        j = get_json(f"https://{host}/v0/postings/{company.config['token']}/{job_id}")
        lists = "\n".join(f"{l.get('text', '')}\n{html_to_text(l.get('content', ''))}" for l in j.get("lists", []))
        return "\n\n".join([j.get("text", ""), j.get("descriptionPlain", ""), lists, j.get("additionalPlain", "")])

    def fetch(self, company, keyword="", since=None):
        token = company.config["token"]
        host = "api.eu.lever.co" if company.config.get("region") == "eu" else "api.lever.co"
        data = get_json(f"https://{host}/v0/postings/{token}?mode=json")
        jobs = []
        for j in data:
            cat = j.get("categories") or {}
            locs = cat.get("allLocations") or [cat.get("location", "")]
            jobs.append(Job(
                source=self.name, company=company.name, external_id=j["id"],
                title=j.get("text", ""), location="; ".join(l for l in locs if l),
                url=j.get("hostedUrl", ""), apply_url=j.get("applyUrl", ""),
                posted_at=parse_iso(j.get("createdAt")),
                remote=j.get("workplaceType") == "remote",
                department=cat.get("team", ""),
            ))
        return jobs
