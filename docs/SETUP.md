# Setup

## 1. Install

| Need | Why | Check |
|---|---|---|
| Python 3.9+ | everything in `jobhunt/` (standard library only, no pip) | `python3 --version` |
| Node.js 18+ | browser automation runner `research/pw.js` | `node --version` |
| Playwright (via npx) | `pw.js` loads it from `~/.npm/_npx` | `npx -y @playwright/mcp@latest --help` once |
| Google Chrome | PDF rendering + the automation browser | `python3 -m jobhunt doctor` |
| macOS | Keychain for the portal password, PDFKit for resume text | see Linux notes below |
| An AI coding assistant | it runs the workflow (Claude Code recommended; any agent that reads AGENTS.md works) | |

## 2. Run the wizard

```bash
python3 -m jobhunt init --resume ~/path/to/resume.pdf
```

It asks (Enter keeps the default):

| Question | Goes to |
|---|---|
| Field: `software`, `accounting`, `generic` (anything else) | which pack in `templates/fields/` is copied to `data/` |
| Name, email, phone, city, state, country, LinkedIn, GitHub/portfolio | `data/answers.json` → `personal` |
| Target job titles, cities in priority order, skip jobs asking more than N years | `data/preferences.json` |
| Years of experience, current company/title, current + expected salary, notice period | `data/answers.json` → `work` |
| Degree, major, college, graduation year | `data/answers.json` → `education` |
| A password for new job-portal accounts (optional) | macOS Keychain, service `jobhunt-portals` (never a file) |

Non-interactive (an AI can collect the answers in chat and write this file):

```bash
cat > /tmp/setup.json <<'EOF'
{"field": "accounting", "first_name": "Priya", "last_name": "Sharma", "email": "priya@example.com",
 "phone_country_code": "+91", "phone": "9xxxxxxxxx", "current_city": "Pune", "state": "Maharashtra", "country": "India",
 "linkedin": "https://www.linkedin.com/in/...", "github": "",
 "roles": "accountant, accounts executive, gst accountant", "locations": "pune, mumbai, remote",
 "total_experience_years": "2", "max_required_years": "3", "current_company": "...", "current_title": "Accountant",
 "current_ctc_lpa": "4.5", "expected_ctc_lpa": "6", "notice_period_days": "30",
 "degree": "B.Com", "major": "Accounting", "school": "...", "graduation_year": "2022",
 "resume": "~/Downloads/resume.pdf"}
EOF
python3 -m jobhunt init --answers /tmp/setup.json --yes
```

`init` never overwrites an existing file, so it is safe to re-run. It also installs the git pre-commit privacy hook and
runs `python3 -m jobhunt build`.

## 3. Finish with the AI

Say "read AGENTS.md and finish my setup". It will:
1. turn `resume/original/<your>.txt` into `resume/master.json` (docs/RESUME.md) and render it for you to check;
2. fill the blanks in `data/my_rules.md` with you (which companies, salary rule, screening style);
3. for a field without a pack, build the keyword list (docs/NEW_FIELD.md);
4. connect Gmail (docs/GMAIL.md) and get you logged in to portals (below).

## Browser

All automation uses one Chrome profile in `.browser-profile/` (gitignored), shared by the Playwright MCP and `research/pw.js`.
Log in once, by hand, to the sites you use:

```bash
node research/pw.js research/open.js --goto https://www.naukri.com/nlogin/login --show --keep
```

(a visible window opens: log in to Naukri, then also open linkedin.com, hirist.tech, instahyre.com... in the same window
and log in; close it with Ctrl-C). Logins persist. Only one browser instance can use the profile at a time.

If you use Claude Code, add the Playwright MCP pointed at the same profile for interactive forms:

```bash
claude mcp add playwright -- npx -y @playwright/mcp@latest --user-data-dir "$PWD/.browser-profile"
```

## Keychain

```bash
security add-generic-password -a you@example.com -s jobhunt-portals -w        # prompts for the password
security add-generic-password -a you@example.com -s jobhunt-portals-alt -w    # optional older password, tried once on sign-in failure
```

## Linux / Windows notes

- Passwords: replace the `security find-generic-password ...` calls with an environment variable (`JOBHUNT_PW`) or your
  OS keyring (`secret-tool` on Linux).
- PDF text (`jobhunt/pdftext.py`) uses macOS PDFKit; on Linux swap in `pdftotext` (poppler). ATS scoring needs it.
- Chrome path: `jobhunt/resume.py` `_chrome()` lists the binaries it looks for; add yours.

## Check

```bash
python3 -m jobhunt doctor
```
