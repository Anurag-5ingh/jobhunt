from .base import Source, register, parse_iso, html_to_text
from ..http import get_json
from ..models import Job


@register
class Workable(Source):
    name = "workable"
    url_patterns = [r"apply\.workable\.com/(?P<token>[\w-]+)"]

    job_url_patterns = [r"apply\.workable\.com/(?P<token>[\w-]+)/j/(?P<id>\w+)"]

    def describe(self, company, job_id, url=""):
        j = get_json(f"https://apply.workable.com/api/v2/accounts/{company.config['token']}/jobs/{job_id}")
        return "\n\n".join([j.get("title", ""), html_to_text(j.get("description", "")),
                            html_to_text(j.get("requirements", "")), html_to_text(j.get("benefits", ""))])

    def fetch(self, company, keyword="", since=None):
        token = company.config["token"]
        data = get_json(f"https://apply.workable.com/api/v1/widget/accounts/{token}")
        jobs = []
        for j in data.get("jobs", []):
            locs = j.get("locations") or [{"city": j.get("city"), "country": j.get("country")}]
            loc = "; ".join(", ".join(x for x in (l.get("city"), l.get("country")) if x) for l in locs)
            jobs.append(Job(
                source=self.name, company=company.name, external_id=j.get("shortcode", ""),
                title=j.get("title", ""), location=loc, url=j.get("url", ""),
                apply_url=j.get("application_url", ""),
                posted_at=parse_iso(j.get("published_on") or j.get("created_at")),
                date_precision="day", remote=bool(j.get("telecommuting")),
                department=j.get("department") or "",
            ))
        return jobs
