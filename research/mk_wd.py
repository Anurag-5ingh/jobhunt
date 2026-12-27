"""Write research/run/wd_<name>.js from jobhunt/browser/workday_apply.js for one job.

usage: python3 research/mk_wd.py <name> <job_url> <workspace> [expected_inr=1800000]
Fills __JOB_URL__, __PDF__, __EXP__, __DESC__ (current + previous job descriptions from <workspace>/form_fields.json)
and the /*ME*/ profile + /*REPO*/ path markers. The output (research/run/) is gitignored: it contains personal data.
"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jobhunt.profile import inject
name, url, ws = sys.argv[1:4]; exp = sys.argv[4] if len(sys.argv) > 4 else '1800000'
ws = Path(ws).resolve()
ff = json.loads((ws / 'form_fields.json').read_text())
desc = [e['description'] for e in ff['experience'][:2]]
js = (ROOT / 'jobhunt/browser/workday_apply.js').read_text()
js = js.replace('__JOB_URL__', url).replace('__PDF__', str(sorted(ws.glob('*.pdf'))[0])).replace('__EXP__', exp).replace('__DESC__', json.dumps(desc))
js = inject(js)
out = ROOT / f'research/run/wd_{name}.js'; out.write_text(js); print(out)
