from urllib.parse import quote

from .base import Source, register, parse_iso, html_to_text
from ..http import get_json
from ..models import Job


@register
class OracleHCM(Source):
    name = "oracle"
    url_patterns = [r"https?://(?P<host>[\w.-]+\.oraclecloud\.com)/hcmUI/CandidateExperience/[a-z]{2}/sites/(?P<site>[\w-]+)"]
    supports_keyword = True
    date_sorted = True

    job_url_patterns = [r"https?://(?P<host>[\w.-]+\.oraclecloud\.com)/hcmUI/CandidateExperience/[a-z]{2}/sites/(?P<site>[\w-]+)/job/(?P<id>\d+)"]

    def describe(self, company, job_id, url=""):
        c = company.config
        url = (f"https://{c['host']}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails"
               f'?expand=all&onlyData=true&finder=ById;Id=%22{job_id}%22,siteNumber={c["site"]}')
        j = (get_json(url).get("items") or [{}])[0]
        return "\n\n".join([j.get("Title", ""), j.get("PrimaryLocation", "")] + [html_to_text(j.get(k, "")) for k in
                            ("ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr")])

    def fetch(self, company, keyword="", since=None):
        c = company.config
        host, site = c["host"], c["site"]
        max_pages = c.get("max_pages", 50 if since else 8)
        jobs, offset = [], 0
        for _ in range(max_pages):
            finder = f"findReqs;siteNumber={site},limit=25,offset={offset},sortBy=POSTING_DATES_DESC"
            if keyword:
                finder += f",keyword={quote(keyword)}"
            url = (f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions"
                   f"?onlyData=true&expand=requisitionList&finder={finder}")
            items = get_json(url).get("items") or [{}]
            reqs = items[0].get("requisitionList") or []
            for j in reqs:
                jobs.append(Job(
                    source=self.name, company=company.name, external_id=str(j["Id"]),
                    title=j.get("Title", ""), location=j.get("PrimaryLocation", ""),
                    url=f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{j['Id']}",
                    posted_at=parse_iso(j.get("PostedDate")), date_precision="day",
                    remote="remote" in (j.get("WorkplaceType") or "").lower(),
                ))
            offset += 25
            if since and jobs and jobs[-1].posted_at and jobs[-1].posted_at < since:
                break
            if len(reqs) < 25 or offset >= items[0].get("TotalJobsCount", 0):
                break
        return jobs
