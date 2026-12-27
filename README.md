# jobhunt — an AI-run job application assistant (any field)

jobhunt finds fresh jobs that fit you, tailors your resume to each job description, fills and submits the applications,
watches your inbox for replies, and keeps everything in one Excel sheet. You talk to an AI coding assistant
(Claude Code, Codex, Cursor, Gemini CLI...) in plain words — "apply to 10 accountant jobs in Pune", "any interview mails?" —
and it drives this toolkit, following the manual in [AGENTS.md](AGENTS.md) and your own rules in `data/my_rules.md`.

It started as one software engineer's job hunt (800+ applications) and is now field-agnostic: software and accounting
packs are included, and `jobhunt lexicon` builds the keyword list for any other field from real job descriptions.

## What it does

- **Search**: company career boards (Workday, Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Oracle, Eightfold, plus
  big-tech sites), Naukri, Hirist, Instahyre and LinkedIn; newest first, ranked by your city priority; filters by years
  required, seniority, excluded companies/titles and (software) programming language.
- **Tailor**: builds a one-page resume per job from your approved bullet variants, scores it like an ATS (target 90/100)
  and checks your resume rules. Never invents employers, titles, dates or degrees.
- **Apply**: Playwright scripts fill portal forms (Workday, Naukri chatbot, Hirist, Instahyre, Lever, Greenhouse,
  SmartRecruiters, Keka...), answer screening questions from your answers file, and review the final page before submitting.
- **Track**: `Applications.xlsx` with Applications, Action Needed (tests, sign-ins) and Found Jobs tabs; every submitted
  resume archived; callback analytics (`jobhunt review`) tell you which channels and resumes get responses.
- **Inbox**: read-only Gmail access to catch assessments, interview invites and rejections.

## Quick start

Requirements: macOS (Keychain + PDF text; Linux works with small changes, see docs/SETUP.md), Python 3.9+ (stdlib only,
no pip installs), Node.js 18+, Google Chrome, and an AI coding assistant.

```bash
git clone https://github.com/<you>/jobhunt.git && cd jobhunt
python3 -m jobhunt init --resume ~/Downloads/my_resume.pdf   # asks field, profile, roles, cities, salary...
python3 -m jobhunt doctor                                     # lists what is left to set up
```

Then open your AI assistant in this folder and say: **"read AGENTS.md and finish my setup"**. It converts your resume into
`resume/master.json`, helps you connect Gmail (read-only, [docs/GMAIL.md](docs/GMAIL.md)) and log in to the job portals once.
After that: **"find and apply to 10 jobs"**.

## Docs

| | |
|---|---|
| [AGENTS.md](AGENTS.md) | The operating manual the AI follows (start here if you are an AI) |
| [docs/SETUP.md](docs/SETUP.md) | Installation, `init` answers file, browser logins, Keychain, Linux notes |
| [docs/GMAIL.md](docs/GMAIL.md) | Connecting Gmail read-only, step by step |
| [docs/CONFIG.md](docs/CONFIG.md) | Every config file and key |
| [docs/RESUME.md](docs/RESUME.md) | The resume format, rules, tailoring and ATS scoring |
| [docs/PORTALS.md](docs/PORTALS.md) | Per-portal playbooks (Naukri, LinkedIn, Workday, Greenhouse, Lever...) |
| [docs/NEW_FIELD.md](docs/NEW_FIELD.md) | Using it for a field without a ready pack (e.g. nursing, design, sales) |
| [docs/PRIVACY.md](docs/PRIVACY.md) | What stays on your machine, and the commit guard |

## Privacy

Your data never enters git: the `.gitignore` is an allow-list (only code, templates and docs are tracked), and a
pre-commit hook (`python3 -m jobhunt privacy-check`) blocks any commit containing your name, email, phone, address or
other values from your profile. Passwords live only in the OS keychain.

## Use responsibly

Apply only to jobs you would actually take, keep answers truthful where it matters (employers, dates, degrees, legal
questions), respect each site's terms, and keep volumes human. The tool is manual-only by design: it acts when you ask.

## License

MIT, see [LICENSE](LICENSE).
