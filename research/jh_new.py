"""Low-token scan filter (2026-12-12): read a scan result saved by research/pw.js (/tmp/jh/<name>.out: JSON list of
"... | slug-ending-in-id" lines from nk_*.js / hr_search.js) and print only jobs never shown before, compactly.
- drops ids already in data/jobs.db (applied/recorded) and ids in data/screened_ids.txt (jobs I judged and SKIPPED:
  record them with `python3 research/jh_new.py --skip <id>...` after reading the JD; shown-but-undecided jobs keep showing)
- drops excluded companies/titles (data/preferences.json scan_skip_companies / scan_skip_titles)
- prints "id | company | title | exp | loc"; full slugs go to /tmp/jh/slugs.json for the apply step (research/jh_urls.py)
Usage: python3 research/jh_new.py /tmp/jh/nk_d5.out [--all]   (--all: also show skipped ids)
       python3 research/jh_new.py --skip <id> [<id>...]"""
import json, re, sqlite3, sys
from pathlib import Path
if sys.argv[1] == '--skip':
    with open('data/screened_ids.txt', 'a') as f: f.write('\n'.join(sys.argv[2:]) + '\n')
    print(f'skipped {len(sys.argv) - 2}'); sys.exit()
rows = json.load(open(sys.argv[1]))
if isinstance(rows, str): rows = json.loads(rows)
keep_all = '--all' in sys.argv
SCREENED = Path('data/screened_ids.txt'); SLUGS = Path('/tmp/jh/slugs.json')
db = sqlite3.connect('data/jobs.db')
seen = {u.rsplit(':', 1)[-1] for (u,) in db.execute('select uid from jobs')}
screened = set(SCREENED.read_text().split()) if SCREENED.exists() and not keep_all else set()
# skip lists from data/preferences.json: scan_skip_companies / scan_skip_titles (regex); defaults: exclude_companies / exclude
_P = json.loads(Path('data/preferences.json').read_text()) if Path('data/preferences.json').exists() else {}
_alt = lambda csv: '|'.join(re.escape(x.strip()) for x in (csv or '').split(',') if x.strip())
NO_CO = re.compile(_P.get('scan_skip_companies') or _alt(_P.get('exclude_companies')) or r'(?!x)x', re.I)
NO_TITLE = re.compile(_P.get('scan_skip_titles') or _alt(_P.get('exclude')) or r'(?!x)x', re.I)
slugs = json.loads(SLUGS.read_text()) if SLUGS.exists() else {}
out, new_ids = [], []
for r in rows:
    parts = [p.strip() for p in r.split('|')]
    slug = parts[0] if len(parts) == 2 else parts[-1]
    m = re.search(r'(\d{6,})\s*$', slug)
    if not m: continue
    jid = m.group(1)
    if jid in seen or jid in screened or jid in new_ids: continue
    if len(parts) >= 6: co, title, exp, loc = parts[2], parts[3], parts[1], parts[4]
    else: co, title, exp, loc = '', parts[1][:110], '', ''
    if NO_CO.search(co) or NO_TITLE.search(title): continue
    new_ids.append(jid); slugs[jid] = slug
    out.append(f"{jid} | {co[:24]} | {title[:55]} | {exp} | {loc[:22]}".replace(' |  |', ' |'))
SLUGS.write_text(json.dumps(slugs))
print('\n'.join(out) or 'nothing new'); print(f'-- {len(out)} new of {len(rows)}', file=sys.stderr)
