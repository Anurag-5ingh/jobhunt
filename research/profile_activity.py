"""Track recruiter activity on job-board profiles (2026-12-07, user: "keep an eye on recruiters checking my profile").

python3 research/profile_activity.py naukri [file]   (no file: reads the newest research/naukri_activity.js result from the session transcript)
Merges into data/profile_activity.json (key: platform|name|company|action), prints NEW entries since the last run,
a per-company summary, and which active companies match applications in jobs.db. Read-only on every platform.
"""
import json
import re
import sqlite3
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STORE = ROOT / 'data' / 'profile_activity.json'
ACTIONS = {'Naukri profile viewed', 'Contact viewed', 'Resume downloaded', 'NVite sent', 'Profile bookmarked'}
WHEN = re.compile(r'(ago|today|yesterday)$', re.I)


def parse_naukri(lines):
    out, i = [], 0
    while i < len(lines):
        # an entry: name, "<role> at <company>" or "<company>", city, "Not specified", [action], [Previous Actions (n)], [when]
        if i + 3 >= len(lines) or lines[i + 3] != 'Not specified':
            i += 1
            continue
        name, org, city = lines[i], lines[i + 1], lines[i + 2]
        company = org.split(' at ', 1)[1] if ' at ' in org else org
        j = i + 4
        action = when = ''
        if j < len(lines) and lines[j] in ACTIONS:
            action, j = lines[j], j + 1
        if j < len(lines) and lines[j].startswith('Previous Actions'):
            j += 1
        if j < len(lines) and WHEN.search(lines[j]):
            when, j = lines[j], j + 1
        out.append({'name': name, 'role': org, 'company': company.strip(), 'city': city,
                    'action': action or 'Naukri profile viewed (recent)', 'when': when})
        i = j
    return out


def from_transcript():
    """The Playwright runner can't write files: take the newest naukri_activity.js result from the session transcripts."""
    logs = sorted(Path.home().glob('.claude/projects/' + str(Path(__file__).resolve().parents[1]).replace('/', '-') + '/*.jsonl'), key=lambda p: p.stat().st_mtime)
    for log in reversed(logs[-3:]):
        for line in reversed(log.read_text(errors='ignore').splitlines()):
            if '\\\\\\"totals\\\\\\"' not in line and '\\"totals\\"' not in line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            for part in json.dumps(rec) and _texts(rec):
                m = re.search(r'### Result\n(".*?")\n', part, re.S)
                if m and '"totals"' in json.loads(m.group(1)):
                    return json.loads(json.loads(m.group(1)))
    sys.exit('no naukri_activity.js result found in the transcripts; run research/naukri_activity.js first')


def _texts(obj):
    if isinstance(obj, dict):
        if isinstance(obj.get('text'), str):
            yield obj['text']
        for v in obj.values():
            yield from _texts(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _texts(v)


def main():
    platform, path = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else '--from-transcript')
    if path == '--from-transcript':
        raw = from_transcript()
    else:
        raw = json.loads(Path(path).read_text())
        if isinstance(raw, str):
            raw = json.loads(raw)
    entries = parse_naukri(raw['list']) if platform == 'naukri' else []
    store = json.loads(STORE.read_text()) if STORE.exists() else {'entries': {}, 'snapshots': []}
    today = str(date.today())
    new = []
    for e in entries:
        key = '|'.join([platform, e['name'], e['company'], e['action']])
        if key not in store['entries']:
            store['entries'][key] = dict(e, platform=platform, first_seen=today)
            new.append(e)
    store['snapshots'].append({'date': today, 'platform': platform, 'totals': raw.get('totals'), 'week': raw.get('week'),
                               'listed': len(entries)})
    STORE.write_text(json.dumps(store, indent=2, ensure_ascii=False))

    db = sqlite3.connect(ROOT / 'data' / 'jobs.db')
    applied = {r[0].lower(): r[1] for r in db.execute(
        "select company, status from jobs where status in ('applied','assessment','interview','rejected','offer')")}

    def match(company):
        c = re.sub(r'\(.*?\)|technologies|technology|services|solutions|software|pvt|ltd|india|consulting', '', company.lower()).strip()
        return next((f'{k} [{v}]' for k, v in applied.items() if c and (c in k or k in c)), '')

    print(f"{platform}: totals (search appearances/recruiter actions, 90d) = {raw.get('totals')}; last 7 days: {raw.get('week')}")
    print(f'{len(entries)} actions listed, {len(new)} new since last run')
    for e in new:
        m = match(e['company'])
        print(f"  NEW  {e['when'] or '-':12} {e['action']:30} {e['company']} ({e['name']}, {e['city']})" + (f'  <- applied: {m}' if m else ''))
    by = {}
    for e in entries:
        by.setdefault(e['company'], []).append(e['action'])
    print('Companies with more than a profile view (strong interest):')
    for c, acts in sorted(by.items(), key=lambda kv: -len(kv[1])):
        strong = [a for a in acts if a in ('Resume downloaded', 'Contact viewed', 'Profile bookmarked')]
        if strong or len(acts) >= 3:
            m = match(c)
            print(f"  {c}: {len(acts)} actions ({', '.join(sorted(set(acts)))})" + (f'  <- applied: {m}' if m else ''))


if __name__ == '__main__':
    main()
