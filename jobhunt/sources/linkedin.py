"""LinkedIn postings for tailor/jd only. Never listed in companies.json, so `search` never fetches LinkedIn;
finding jobs is the separate `jobhunt linkedin` command (see jobhunt/linkedin.py for the safety rules)."""
from .base import Source, register


@register
class LinkedIn(Source):
    name = "linkedin"
    job_url_patterns = [r"linkedin\.com/jobs/view/(?:[\w-]*?-)?(?P<id>\d{6,})", r"currentJobId=(?P<id>\d{6,})"]

    def fetch(self, company, keyword="", since=None):
        raise RuntimeError("LinkedIn is not part of `search`; use `python3 -m jobhunt linkedin`")

    def describe(self, company, job_id, url=""):
        from ..linkedin import details, jd_text
        return jd_text(details(job_id))  # cached by `jobhunt linkedin`, so normally no request at all
