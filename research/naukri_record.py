"""Record a job applied to through a job board's own Apply button (no tailored workspace), then mark it applied.

python3 research/naukri_record.py <job-id> "<Company>" "<Title>" "<Location>" <url> [note]
The source comes from the URL host (naukri, hirist, instahyre, wellfound); default naukri.
"""
import subprocess
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from jobhunt.search import DB_FILE
from jobhunt.sources.base import Job
from jobhunt.store import Store

jid, company, title, loc, url = sys.argv[1:6]
source = next((s for s in ("hirist", "instahyre", "wellfound") if s + "." in url), "naukri")
note = sys.argv[6] if len(sys.argv) > 6 else f"{source.title()} Apply (profile resume)"
job = Job(source, company, jid, title, loc, url)
Store(DB_FILE).upsert([job])
subprocess.run([sys.executable, "-m", "jobhunt", "mark", "applied", job.uid, "--status-url", url, "--note", note], check=True)
