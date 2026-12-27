"""Filter LinkedIn hiring posts (research/li_posts.js output) into outreach leads -> data/outreach.json.
usage: python3 research/outreach_filter.py /tmp/jh/li_posts.json [--all]   (prints the new leads)"""
import json, re, sys, hashlib, datetime
from pathlib import Path
OUT = Path('data/outreach.json')
leads = json.loads(OUT.read_text()) if OUT.exists() else []
seen = {l['key'] for l in leads}
posts = json.load(open(sys.argv[1]))
EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
ROLE = re.compile(r'\b(software (engineer|developer)|sde\s?-?\s?(1|2|i|ii)?|backend|back-end|full[ -]?stack|java developer|node(\.?js)? developer|python developer|spring boot|platform engineer|developer)\b', re.I)
TECH = ['Java', 'Spring Boot', 'Node.js', 'NestJS', 'TypeScript', 'JavaScript', 'Python', 'FastAPI', 'Django', 'React', 'AWS', 'Kafka', 'Microservices', 'PostgreSQL', 'MongoDB', 'Docker', 'Kubernetes', 'LLM', 'GenAI']
TECHRE = {t: re.compile(r'\b' + re.escape(t).replace(r'\.', r'\.?') + r'\b', re.I) for t in TECH}
BAD_LANG = re.compile(r'\b(\.net|c#|golang|kotlin|scala|ruby|php|c\+\+|salesforce|sap|servicenow|ios|android|flutter)\b', re.I)
NON_INDIA = re.compile(r'\b(usa|u\.s\.|united states|w2|c2c|h1b|green card|gc holders?|arizona|texas|california|new york|new jersey|dallas|chicago|uk only|london|canada|toronto|dubai|uae|singapore|malaysia|europe|germany|\$\d+\s*/\s*h(ou)?r|per hour|usd)\b', re.I)
SEEKER = re.compile(r'(open to work|#opentowork|i am (currently )?looking for|i\'m (currently )?looking for|seeking (new )?opportunit|actively looking|my resume|hire me)', re.I)
AGENCY = re.compile(r'\b(staffing|recruitment agency|placement|consultancy|our client|for one of (our|my) clients?|on behalf of|third[- ]party|data annotation|ai trainer|train (advanced )?ai|outlier|mercor|turing\.com|braintrust)\b', re.I)
SENIOR = re.compile(r'\b(([6-9]|1\d)\s*\+?\s*(-\s*\d+\s*)?(yrs|years))\b', re.I)
INDIA = re.compile(r'\b(india|bangalore|bengaluru|hyderabad|pune|gurgaon|gurugram|noida|delhi|ncr|chennai|mumbai|kolkata|ahmedabad|remote.{0,20}india|kochi|jaipur|indore|chandigarh)\b', re.I)
# user 2026-12-20: only GOOD companies (product cos, well-funded startups, top MNCs/banks paying 18 LPA+), full-time only
GOOD = re.compile(r'\b(' + '|'.join([
 'rubrik','atlassian','salesforce','adobe','intuit','uber','razorpay','phonepe','zepto','swiggy','zomato','eternal','blinkit','flipkart','meesho',
 'myntra','paytm','groww','zerodha','upstox','dream11','dream sports','sharechat','inmobi','freshworks','zoho','postman','browserstack',
 'chargebee','hasura','clevertap','moengage','druva','icertis','sprinklr','innovaccer','mindtickle','darwinbox','leadsquared','whatfix','highradius',
 'rippling','gusto','stripe','mastercard','paypal','american express','amex','goldman sachs','morgan stanley','deutsche bank','barclays',
 'walmart','lowe.?s','tesco','sap labs','cisco','vmware','broadcom','nutanix','servicenow','workday','zscaler','palo alto',
 'crowdstrike','cloudflare','hashicorp','twilio',
 'thoughtspot','unacademy','physicswallah','byju','upgrad','cars24','spinny','rapido','delhivery','shiprocket','urban company',
 'nykaa','lenskart','licious','bigbasket','juspay','m2p','pine labs','billdesk','cashfree',
 'park\+','acko','digit insurance','policybazaar','pb fintech','info edge','naukri','makemytrip','goibibo','cleartrip','ixigo','agoda','booking\.com',
 'expedia','airbnb','nvidia','qualcomm','samsung','siemens','bosch','philips','ge healthcare','honeywell','thomson reuters',
 'jp ?morgan','wells fargo','hsbc','standard chartered','ubs','nomura','blackrock','de shaw','tower research','graviton','optiver','media\.net',
 'directi','sprinklr','observe\.ai','yellow\.ai','haptik','gupshup','uniphore','sarvam','krutrim','ather','turtlemint','khatabook','okcredit',
 'epam','thoughtworks','publicis sapient','nagarro','globant','grid dynamics','tekion','fivetran','gainsight','coinbase','coindcx','coinswitch',
 'kotak','hdfc','icici','axis bank','yes bank','angel one','smallcase','indmoney','interviewbit','licious','tata 1mg','pharmeasy',
 'practo','healthifyme','cult\.fit','curefit','dunzo','chegg','arcesium','fidelity','vanguard','state street',
 'northern trust','blackstone','ey gds','deloitte','pwc','kpmg','fampay','sliceit','bharatpe','mobikwik','freecharge',
 'hotstar','jiohotstar','disney','netflix','spotify','warner','paramount','electronic arts','ubisoft','rockstar','zynga','mpl','winzo',
 'games24x7','nazara','headout','classplus','teachmint','eruditus','simplilearn','great learning','emeritus','servify','vymo','capillary',
 'mfine','wysa','sigtuple','qure','niramai','zenoti','amagi','kissflow','chargebee','signzy','perfios','hyperverge','idfy','credgenics','lentra','zolve'])
 + r')\b', re.I)
new = []
for p in posts:
    t = p.get('text', ''); full = t + ' ' + p.get('headline', '')
    key = hashlib.md5((p.get('author', '') + t[:200]).encode()).hexdigest()[:12]
    if key in seen: continue
    seen.add(key)
    why = []
    if SEEKER.search(t): why.append('job seeker')
    if not re.search(r'hiring|we.?re looking|looking for|opening|vacanc|join (our|my) team|apply|send (your )?(cv|resume)|share (your )?(cv|resume)|referral', t, re.I): why.append('not a hiring post')
    if NON_INDIA.search(full) and not INDIA.search(t): why.append('not India')
    if AGENCY.search(full): why.append('agency/gig')
    if not ROLE.search(t): why.append('no SWE role')
    if BAD_LANG.search(t) and not re.search(r'\b(java|node|python|typescript)\b', t, re.I): why.append('other language')
    if SENIOR.search(t) and not re.search(r'\b[0-4]\s*(\+|-|to)\s*\d*\s*(yrs|years)', t, re.I): why.append('6+ yrs')
    emails = sorted(set(EMAIL.findall(t)) | set(p.get('mails', [])))
    hl = p.get('headline', '')
    corp = [e for e in emails if not re.search(r'@(gmail|yahoo|outlook|hotmail|rediffmail|icloud)\.', e, re.I)]
    if not corp and re.search(r'job (alerts?|updates?|referrals?)|helping job ?seekers|career (curator|education|opportunit)|content creator|followers|trainer|student|community|jobs? (portal|board)|hiring updates|placement|upskill', hl + ' ' + p.get('author', ''), re.I): why.append('job-alert/aggregator account')
    if re.search(r'\bfreshers?\b|batch\s*:?\s*20\d\d|internship|0\s*-\s*[12]\s*(yrs|years)|mass hiring', t, re.I) and not re.search(r'\b[2-5]\s*\+?\s*(-\s*\d+\s*)?(yrs|years)', t, re.I): why.append('freshers')
    if re.search(r'\b(infosys|wipro|tcs|cognizant|capgemini|accenture|hcl|tech mahindra|ltimindtree|mphasis)\b', t, re.I): why.append('mass low payer')
    if re.search(r'riyadh|saudi|bangladesh|dhaka|\.ca\b|canada|karachi|lahore', t + ' ' + p.get('author',''), re.I): why.append('not India')
    if re.search(r'embedded|c/c\+\+|power platform|power apps|mendix|outsystems', t, re.I): why.append('other stack')
    if re.search(r'consult|outsourc|staffing|teamware|nextmantra|hiring logs', p.get('author','') + ' ' + hl, re.I): why.append('agency/gig')
    if re.search(r'\bcontract(ual)?\b|\bc2h\b|contract[- ]to[- ]hire|freelanc|\d+\s*-?\s*months?\b.{0,20}(project|engagement|duration)|part[- ]time', t, re.I): why.append('contract/not full-time')
    if not GOOD.search(t + ' ' + p.get('headline', '') + ' ' + p.get('author', '')): why.append('not a known good company')
    if re.search(r'talentjobora|investoxpert|\.com\.sa\b|\.ae\b', t, re.I): why.append('suspicious mail domain')
    if not emails and not re.search(r'\b(dm|inbox|message) me\b|drop (me )?a (dm|message)|ping me|reach out to me|comment .{0,20}(interested|resume)', t, re.I): why.append('no contact (email/DM)')
    techs = [k for k, r in TECHRE.items() if r.search(t)]
    first = next((l for l in t.split('\n') if len(l) > 15), t[:120])
    company = ''
    m = re.search(r'(?:at|@|join)\s+([A-Z][\w&.\- ]{1,40}?)(?=[\s,.!|:\n]|$)', t)
    if m: company = m.group(1).strip()
    hm = re.search(r'(?:@|at)\s*([A-Z][\w&.\- ]{1,40})', p.get('headline', ''))
    if hm and not company: company = hm.group(1).strip()
    lead = {'key': key, 'found': datetime.date.today().isoformat(), 'source': 'LinkedIn post', 'search': p.get('kw'),
            'company': company, 'person': p.get('author', ''), 'person_title': p.get('headline', '')[:120], 'posted': p.get('when', ''),
            'link': p.get('profile', ''), 'emails': emails, 'dm_ok': bool(re.search(r'\b(dm|inbox|message) me\b|drop (me )?a (dm|message)', t, re.I)),
            'role': first[:140], 'tech': techs, 'ext_links': p.get('ext', [])[:3], 'status': 'new' if not why else 'rejected', 'why': why, 'text': t[:1500]}
    leads.append(lead)
    if not why: new.append(lead)
OUT.write_text(json.dumps(leads, indent=1, ensure_ascii=False))
for l in new:
    print(f"{l['company'] or '?'} | {l['person']} ({l['person_title'][:50]}) | {', '.join(l['emails']) or ('DM' if l['dm_ok'] else '-')} | {l['role'][:70]} | {', '.join(l['tech'][:6])} | {l['link']}")
print(f'-- {len(new)} leads kept of {len(posts)} posts; {sum(1 for l in leads if l["status"] != "rejected")} total leads in data/outreach.json')
