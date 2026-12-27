"""Final-page review (user, 2026-12-12: "review every application at the last page with JD context and make edits").
Before every Submit:
  1. dump the page: run jobhunt/browser/review_dump.js (MCP browser_run_code_unsafe filename, or research/pw.js) -> /tmp/jh/review.txt
     (MCP: the script returns the text; save it with browser_evaluate filename=/tmp/jh/review.txt, or paste-free via pw.js)
  2. python3 research/review_check.py <workspace> [/tmp/jh/review.txt]
Prints only problems (WARN/FIX) plus the JD context needed to judge them; "REVIEW OK" when nothing is wrong.
Checks: identity, contact, current job, education, CTC/notice, field of study, years answers vs JD and screening rules,
"No"/"0" answers to skill questions, autofill leftovers (old address, Electrical, blank company), resume upload present,
and the JD gaps (skills the JD asks for that the resume never shows; years required; title words; job location)."""
import json, re, sys
from pathlib import Path

ws = Path(sys.argv[1]); dump = Path(sys.argv[2] if len(sys.argv) > 2 else '/tmp/jh/review.txt')
t = dump.read_text(); low = t.lower()
a = json.load(open('data/answers.json')); p, w, e = a['personal'], a['work'], a['education']
sys.path.insert(0, '.'); from jobhunt.profile import me; ME = me()
CUR = str(ME['current_ctc']); EXP = str(ME['expected_ctc']); MINY = int(float(ME['years'] or 0))
def lakh(v):  # '11.5' -> r'11\.5|11,?50,?000'
    try: n = int(round(float(v) * 100000))
    except ValueError: return re.escape(v)
    s = f'{n:,}'; ind = f'{n // 100000},{n % 100000 // 1000:02d},{n % 1000:03d}' if n >= 100000 else s
    return rf'\b{re.escape(v)}\b|' + '|'.join({re.escape(x).replace(',', ',?') for x in (s, ind)}) + rf'|{re.escape(str(float(v) / 10))}'
jd = (ws / 'jd.txt').read_text() if (ws / 'jd.txt').exists() else ''
rep = (ws / 'report.txt').read_text() if (ws / 'report.txt').exists() else ''
job = json.loads((ws / 'job.json').read_text()) if (ws / 'job.json').exists() else {}
out = []
def warn(msg): out.append('WARN ' + msg)

# identity / contact / current job / education: present and not contradicted
for label, val in [('name', ME['last_name'].lower()), ('email', p['email'].lower()), ('phone', p['phone'])]:
    if val not in re.sub(r'[\s()+-]', '', low) and val not in low: warn(f'{label} not on the page ({val})')
cur_co = (ME['current_company'] or '').split(' ')[0].lower()
if cur_co and cur_co not in low: warn(f'current company {ME["current_company"]} not shown (blank current company?)')
if re.search(r'electrical', low): warn('"Electrical" on the page: field of study must be Electronics/IT/CS (never Electrical)')
for old in [x for x in (a.get('autofill_wrong') or '').split('|') if x and x != 'electrical' and x != cur_co]:  # stale autofill values (answers.json)
    if re.search(rf'\b{old}\b', low) and old not in (job.get('location', '') + jd[:3000]).lower(): warn(f'stale autofill value on the page: {old}')
for oldt, newt in (a.get('title_fixes') or {}).items():  # old job titles a saved portal profile may carry
    if re.search(oldt, low): warn(f'old title on the page ({oldt}): should be "{newt}"')
edu_on_page = re.search(r'school|university|college|degree|education|graduation', low)
school_key = ' '.join(e['school'].lower().split()[:2])
for k in [school_key, str(e['graduation_year'])]:
    if edu_on_page and k not in low and not (k == school_key and re.search(r'school or university\s*\n\s*others?\b', low)): warn(f'education detail missing: {k}')
# money / notice: every number next to the keyword
def near(rx, span=80):
    return [m.group(0) for m in re.finditer(rf'(?:{rx}).{{0,{span}}}', low, re.S)]
for s in near(r'expected (ctc|salary|compensation)|salary expectation'):
    if not re.search(lakh(EXP) + ('|' + lakh(str(ME['expected_ctc_big'])) if ME['expected_ctc_big'] else ''), s): warn(f'expected CTC not {EXP} LPA: ' + s[:90].replace('\n', ' '))
for s in near(r'current (ctc|salary|compensation)'):
    if not re.search(lakh(CUR), s): warn(f'current CTC not {CUR} LPA: ' + s[:90].replace('\n', ' '))
for s in near(r'notice period', 60):
    if re.search(r'\b(30|45|60|90)\s*days|1 month|2 months|3 months', s): warn('notice period not immediate: ' + s[:90].replace('\n', ' '))
# years answers: never below the user's years (ME.years) or below the JD minimum (screening rule)
mreq = re.search(r'Years: required (\d+)', rep); req = int(mreq.group(1)) if mreq else 0
for m in re.finditer(r'(?<!work )(years?|experience)(?! \d+\n)[^\n]{0,120}\n?\s*[:=-]?\s*(\d{1,2}(?:\.\d)?)\s*(?:years?|yrs?)?\b', low):
    n = float(m.group(2))
    if n < MINY or (req and n < req): warn(f'years answer {m.group(2)} below {max(MINY, req)}: ' + m.group(0)[:90].replace('\n', ' '))
for m in re.finditer(r'(do you have|have you|are you)[^\n?]{0,140}\?\s*\n?\s*(no|0)\b', low):
    pre = low[max(0, m.start() - 80):m.start()]; pre = re.split(r'[?:]\s|\n\s*\n|\n(?:yes|no|\d+)\n', pre)[-1]
    q = pre + m.group(0)  # same question only ('how many weeks of notice ... are you required')
    if not re.search(r'visa|sponsor|relative|related|previously|ex-?employ|employed by|contractor|criminal|convict|disabilit|veteran|non-?compete|government|notice', q):
        warn('skill/condition answered No: ' + q[:110].replace('\n', ' '))
if not re.search(r'\.pdf|resume|cv', low): warn('no resume/CV visible on the page: check the upload')
vals = '\n'.join(l for l in low.split('--- fields ---')[-1].split('\n') if l.startswith('= '))  # chosen values only
if re.search(r'^= (select\.\.\.|please select|-- ?select)', vals, re.M): warn('an unselected dropdown is still showing "Select..."')

# JD context for the human check (resume vs JD)
ctx = []
m = re.search(r'ATS score: (\d+)', rep); ctx.append(f"ATS {m.group(1) if m else '?'} | JD years {req or 'n/a'} | job: {job.get('company', '?')} - {job.get('title', '?')} ({job.get('location', '?')})")
m = re.search(r'Hard skills missing:(.*?)(?:\n[A-Z])', rep, re.S)
if m and m.group(1).strip(): ctx.append('JD skills NOT on resume: ' + re.sub(r'\s+', ' ', m.group(1)).strip()[:300])
m = re.search(r'JD title: .*\(title words not on resume: ([^)]*)\)', rep)
if m and m.group(1).strip(): ctx.append('JD title words not on resume: ' + m.group(1))
m = re.search(r'Matched by synonym; use the JD\'s exact wording somewhere: (.*)', rep)
if m: ctx.append('JD exact wording to consider: ' + m.group(1)[:250])
if re.search(r'\bFAIL\b', rep): ctx.append('report has FAIL lines: fix and re-render before submitting')

print('\n'.join(out) if out else 'REVIEW OK (no form problems found)')
print('-- JD context: ' + '\n-- '.join(ctx))
