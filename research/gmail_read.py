"""Read-only Gmail access (stdlib only). GET requests only: search + read, never modifies mail (AGENTS.md: Gmail is read-only).

One-time setup (docs/GMAIL.md): put your Google OAuth "Desktop app" client JSON at ~/.jobhunt-gmail/gcp-oauth.keys.json, then
  python3 -I research/gmail_read.py auth          # opens Google consent for the gmail.readonly scope, saves the token
Use:
  python3 -I research/gmail_read.py search "<gmail query>" [max]
  N=1500 python3 -I research/gmail_read.py read <id> [<id> ...]
  python3 -I research/gmail_read.py links <id> [<id> ...]   (anchor text -> href from the HTML part; for invite/apply links)

Credentials dir: $JOBHUNT_GMAIL_DIR, else ~/.jobhunt-gmail, else ~/.gmail-mcp (the Gmail MCP server's files, if you use it).
"""
import json, os, sys, urllib.request, urllib.parse, base64, re, html
SCOPE = 'https://www.googleapis.com/auth/gmail.readonly'
H = os.environ.get('JOBHUNT_GMAIL_DIR') or next((d for d in (os.path.expanduser('~/.jobhunt-gmail/'), os.path.expanduser('~/.gmail-mcp/'))
                                                 if os.path.exists(os.path.join(d, 'credentials.json'))), os.path.expanduser('~/.jobhunt-gmail/'))
H = os.path.join(H, '')
def keys():
    for d in (H, os.path.expanduser('~/.jobhunt-gmail/'), os.path.expanduser('~/.gmail-mcp/')):
        f = os.path.join(d, 'gcp-oauth.keys.json')
        if os.path.exists(f):
            k = json.load(open(f)); return k.get('installed') or k.get('web')
    sys.exit('no OAuth client: save it as ~/.jobhunt-gmail/gcp-oauth.keys.json (docs/GMAIL.md)')
def auth():
    """Loopback OAuth flow (Desktop app client): read-only scope, token saved to ~/.jobhunt-gmail/credentials.json."""
    import http.server, secrets, webbrowser
    k = keys(); state = secrets.token_urlsafe(16); got = {}
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get('state', [''])[0] == state: got.update({x: v[0] for x, v in q.items()})
            self.send_response(200); self.end_headers(); self.wfile.write(b'jobhunt: Gmail connected (read-only). You can close this tab.')
        def log_message(self, *a): pass
    srv = http.server.HTTPServer(('127.0.0.1', 0), Handler); redirect = 'http://127.0.0.1:%d' % srv.server_port
    url = 'https://accounts.google.com/o/oauth2/v2/auth?' + urllib.parse.urlencode({'client_id': k['client_id'], 'redirect_uri': redirect,
        'response_type': 'code', 'scope': SCOPE, 'access_type': 'offline', 'prompt': 'consent', 'state': state})
    print('Open this URL and allow read-only access:\n' + url); webbrowser.open(url)
    while 'code' not in got and 'error' not in got: srv.handle_request()
    if 'error' in got: sys.exit('denied: ' + got['error'])
    d = urllib.parse.urlencode({'code': got['code'], 'client_id': k['client_id'], 'client_secret': k['client_secret'],
                                'redirect_uri': redirect, 'grant_type': 'authorization_code'}).encode()
    tok = json.load(urllib.request.urlopen('https://oauth2.googleapis.com/token', d))
    out = os.path.expanduser('~/.jobhunt-gmail/'); os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'credentials.json'), 'w') as f: json.dump(tok, f)
    os.chmod(os.path.join(out, 'credentials.json'), 0o600)
    print('saved ' + out + 'credentials.json (scope: gmail.readonly)')
if len(sys.argv) > 1 and sys.argv[1] == 'auth':
    auth(); sys.exit(0)
k = keys()
c = json.load(open(H + 'credentials.json'))
def token():
    d = urllib.parse.urlencode({'client_id': k['client_id'], 'client_secret': k['client_secret'], 'refresh_token': c['refresh_token'], 'grant_type': 'refresh_token'}).encode()
    return json.load(urllib.request.urlopen('https://oauth2.googleapis.com/token', d))['access_token']
T = token()
def get(path):
    r = urllib.request.Request('https://gmail.googleapis.com/gmail/v1/users/me/' + path, headers={'Authorization': 'Bearer ' + T})
    return json.load(urllib.request.urlopen(r))
def body(p):
    out = []
    def walk(x):
        if x.get('mimeType', '').startswith('text/') and x.get('body', {}).get('data'):
            t = base64.urlsafe_b64decode(x['body']['data']).decode('utf8', 'ignore')
            if 'html' in x['mimeType']: t = html.unescape(re.sub(r'<[^>]+>', ' ', re.sub(r'(?s)<(style|script).*?</\1>', '', t)))
            out.append((x['mimeType'], t))
        for y in x.get('parts', []): walk(y)
    walk(p)
    plain = [t for m, t in out if m == 'text/plain']
    if plain and len(plain[0].strip()) < 40: plain = []  # 'Please Enable HTML' stubs (hirist): use the HTML part
    return re.sub(r'\s+', ' ', (plain or [t for m, t in out if 'html' in m] or [t for m, t in out] or [''])[0])
if sys.argv[1] == 'search':
    r = get('messages?' + urllib.parse.urlencode({'q': sys.argv[2], 'maxResults': sys.argv[3] if len(sys.argv) > 3 else 50}))
    for m in r.get('messages', []):
        d = get('messages/%s?format=metadata&metadataHeaders=From&metadataHeaders=Subject&metadataHeaders=Date' % m['id'])
        h = {x['name']: x['value'] for x in d['payload']['headers']}
        print(m['id'], '|', h.get('Date', '')[:16], '|', h.get('From', '')[:45], '|', h.get('Subject', '')[:90])
elif sys.argv[1] == 'links':
    def raw(x, acc):
        if 'html' in x.get('mimeType', '') and x.get('body', {}).get('data'): acc.append(base64.urlsafe_b64decode(x['body']['data']).decode('utf8', 'ignore'))
        for y in x.get('parts', []): raw(y, acc)
        return acc
    for i in sys.argv[2:]:
        d = get('messages/%s?format=full' % i); print('=====', i)
        for h in raw(d['payload'], []):
            for q1, q2, txt in re.findall(r'(?is)<a[^>]+href=(?:"([^"]+)"|\'([^\']+)\')[^>]*>(.*?)</a>', h):
                href = q1 or q2
                t = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', txt))).strip()
                if t and not re.search(r'unsubscribe|privacy|terms|facebook|twitter|linkedin|instagram|youtube|google play|app store', t + href, re.I): print(t[:50], '->', html.unescape(href))
else:
    for i in sys.argv[2:]:
        d = get('messages/%s?format=full' % i)
        h = {x['name']: x['value'] for x in d['payload']['headers']}
        print('=====', i, h.get('From'), '|', h.get('Subject'), '|', h.get('Date')); print(body(d['payload'])[:int(os.environ.get('N', 1500))])
