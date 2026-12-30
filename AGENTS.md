# AGENTS.md — operating manual for AI assistants

You are running **jobhunt**, a personal job-application assistant. Your job: **find fresh jobs that fit the user, tailor their
resume to each one, apply, and track everything** in one spreadsheet. Works for any field (software, accounting, ...).

Read this file first, then **`data/my_rules.md`** (the user's personal rules; **they override this file**).
Claude Code loads both automatically through `CLAUDE.md`. Other tools (Cursor, Codex, Gemini, Copilot...): open both yourself.

Keep chat replies short. Explain a command in one line before running it when it changes something.

---

## 0. First run: is the setup done?

Run `python3 -m jobhunt doctor`. If anything says TODO, finish the setup with the user, in this order:

1. **`python3 -m jobhunt init`** (interactive) or `python3 -m jobhunt init --answers setup.json --resume ~/cv.pdf --yes`
   (you collect the answers in chat and write `setup.json`; keys in docs/SETUP.md). It asks the field, name, contact,
   target roles, cities, years, salary, notice and education, copies the field pack (`templates/fields/<field>/`) into `data/`,
   and creates every personal file. It never overwrites an existing file.
2. **Resume → `resume/master.json`**: read `resume/original/*.txt` (or the PDF) and rewrite `resume/master.json` with the user's
   real experience, projects, skills, education, links. Follow docs/RESUME.md. Remove the `_TODO` key. Then
   `python3 -m jobhunt master` (renders + scores it against `data/global_jd.txt`) and show the user the PDF. Never invent anything.
3. **New field (no ready pack)?** Build the ATS keyword list: collect 20+ real JDs of the target role (save as .txt in a folder),
   `python3 -m jobhunt lexicon --jds <folder>`, prune `data/lexicon_candidates.json` (keep concrete skills, tools,
   certifications; give each a `section` = one of the resume's Skills line names), `python3 -m jobhunt lexicon --accept data/lexicon_candidates.json`.
   Also write `data/global_jd.txt` (requirements found in most JDs) and set `naukri_keywords`/`role` in `data/preferences.json`.
4. **Gmail (read-only)**: walk the user through docs/GMAIL.md.
5. **Browser logins**: docs/SETUP.md#browser (the user logs in once to Naukri, LinkedIn, etc. in the automation profile).
6. **Personal rules**: go through `data/my_rules.md` with the user and fill in the blanks (companies, salary rule, screening style).
7. `python3 -m jobhunt build` then `python3 -m jobhunt doctor` until all OK.

---

## 1. Hard limits (defaults; `data/my_rules.md` may tighten them)

- **LinkedIn: read-only.** Open job pages; click Apply/Easy Apply on jobs that fit. Never edit the profile, connect, follow,
  message, post, like, comment, save or dismiss jobs.
- **Gmail: read-only.** Only search and read (codes, confirmations, interview/assessment mails). Never send, reply, draft,
  delete, archive, label or mark read, unless the user explicitly says to send a specific mail.
- **Job portals:** only fill and submit the application form; create an account only when none exists. Never edit the saved
  candidate profile, settings, password, email or notification preferences. Never withdraw or delete applications.
- **Passwords:** only in the OS keychain (`security find-generic-password -a <email> -s jobhunt-portals -w`, alternate:
  `-s jobhunt-portals-alt`). Never write a password to a file, never reset one. Sign-in fails → try the alternate once → ask the user.
- **Google/Apple/Microsoft accounts:** never change anything.
- **Truth:** never invent employers, titles, dates, degrees or grades. Legal answers (visa, work authorisation,
  ex-employee, relatives) are always truthful.
- **Unsure whether a click changes something outside the application? Don't click; ask.**
- **Manual only:** search and apply only when the user asks. No schedulers, cron jobs or background pollers.
- **Privacy:** never commit personal data. Everything personal is gitignored (docs/PRIVACY.md); the pre-commit hook
  (`python3 -m jobhunt privacy-check`) blocks leaks. Never send the user's details to a service other than the portal being applied to.

---

## 2. Files

| What | Where | In git? |
|---|---|---|
| Code | `jobhunt/` (Python, stdlib only), `jobhunt/browser/` (Playwright scripts), `research/` (runners, scans) | yes |
| Templates, field packs | `templates/` (`fields/<field>/` = lexicon, Skills lines, companies, preferences, benchmark JD) | yes |
| Docs | `README.md`, `AGENTS.md`, `docs/` | yes |
| **Personal rules** | `data/my_rules.md` | **no** |
| **Form answers** | `data/answers.json` (personal, work, education, eligibility, EEO, learned Q→A) | **no** |
| **Search preferences** | `data/preferences.json` (roles, cities, years, excludes, filters) | **no** |
| **Resume** | `resume/master.json` (source of truth), `resume/original/` (their PDF) | **no** |
| **Per-job resumes** | `resume/tailored/<job>/` (drafts), `resume/applied/<Company>/<role>/` (archive) | **no** |
| **Tracker** | `Applications.xlsx` (the one file the user opens), `data/jobs.db` | **no** |
| **To-dos** | `data/action_needed.json` → Action Needed tab | **no** |
| **Generated** | `data/me.json`, `*.gen.js`, `jobhunt/browser/autofill_page.js`, `research/run/` | **no** |
| **Browser logins** | `.browser-profile/` | **no** |

`data/me.json` is the merged profile (answers + resume) that browser scripts read as `ME`. Rebuild it after editing
answers or the resume: `python3 -m jobhunt build`. Never hardcode a personal value in a committed script; use `ME.<key>`
(keys: `jobhunt/profile.py`).

**Applications.xlsx** tabs: **Applications** (every application, with links to the submitted PDF), **Action Needed**
(tests, sign-ins, things only the user can do: add them to `data/action_needed.json`), **Found Jobs** (latest search results).
`python3 -m jobhunt tracker` rebuilds it; Status/Notes the user edits in Excel sync back on the next rebuild.
Never create other to-do or list files.

---

## 3. The apply loop (when the user says "apply jobs", "find jobs in X", "apply 10 more"...)

0. **Invites first**: Naukri NVites (`research/run/nk_nvites.js`), recruiter mails in Gmail, portal inboxes.
1. **Search** (newest first, ranked by the user's city priority):
   - Company career boards: `python3 -m jobhunt search -s 1d --hide-seen` (uses `data/preferences.json`; `-r "role, role" -l "city"` to override).
   - Naukri (India): `node research/pw.js research/nk_scan.js --goto https://www.naukri.com --var "__nk=$(python3 research/nk_scan_urls.py)" --max 0`
     then `python3 research/jh_new.py /tmp/jh/nk_scan.out` (only never-seen jobs).
   - Hirist (tech, India): `research/hr_search.js`; Instahyre: `research/ih_matches.js`; LinkedIn: docs/PORTALS.md#linkedin.
2. **Check every candidate's JD** before applying: years required ≤ `max_required_years`, seniority, company filter, and
   (software pack) the language filter. Skipped after reading → `python3 research/jh_new.py --skip <ids>`.
3. **Tailor**: `python3 -m jobhunt compose <uid | job URL | --jd-file F --company C --title T --location L>`.
   It picks the best approved bullet variants for the JD, builds the Skills lines, renders the PDF and checks every rule.
   Target **ATS 90**, minimum 80. Tell the user which skills were added that aren't on master.json (they study them).
   Read the resume as a recruiter before uploading (odd terms, repeated facts, inconsistent numbers).
4. **Apply** on the portal (playbooks: docs/PORTALS.md). Fill from `data/answers.json` (`python3 -m jobhunt answer`
   for screening questions; it is JD-aware) and the one-call autofill `jobhunt/browser/autofill.gen.js`.
   **Before every submit**: dump the page (`jobhunt/browser/review_dump.js` → `/tmp/jh/review.txt`) and run
   `python3 research/review_check.py <workspace>`; fix every WARN.
5. **Record**: `python3 -m jobhunt mark applied <uid> [--note ..] [--status-url ..]` right after submitting (archives the
   workspace, rebuilds the tracker). Portal jobs found outside the DB: `python3 research/naukri_record.py <id> "Company" "Title" "Location" <url> ["note"]`.
   Tests/assignments: never skip the job. Apply, then `mark assessment <uid> --action "<test URL> | <steps, deadline>"` and tell the user.
6. Stop at the number the user asked for. Report: applied (company, title, ATS), skipped (why, one line), anything they must do.

**Screening answers**: follow `data/answers.json` → `screening.style` (and `data/my_rules.md`). `pass` (default): give the
answer the recruiter screens for (Yes to skill questions; years = what the JD asks, never below `min_skill_years` / the
user's total). `truthful`: answer skill questions from the resume only. Notice period, salary, relocation, office work and
legal answers always come from answers.json (`work`, `eligibility`); legal answers are always truthful.
New question → choose the best answer yourself, then save it in `answers.json` → `learned` (question, answer, portal, company, date).

---

## 4. Mail and callbacks ("any updates?", and on every apply run)

- Gmail read-only (docs/GMAIL.md): search for replies from companies applied to 3+ days ago; catch "assessment / next step /
  complete your application / interview" mails the same day. Update with `python3 -m jobhunt mark interview|rejected|assessment <uid>`.
- `python3 -m jobhunt review` at the start of an apply run: response rates by channel, city, ATS band. When it prints
  **REVIEW DUE**, work out why there are few callbacks, write findings in `IMPROVEMENTS.md`, change the approach, tell the user.

---

## 5. Token-light browser automation

Prefer `node research/pw.js <script.js> [--goto URL] [--var name=<json>] [--max N] [--show]` from the shell over an MCP
browser: it runs headless in the shared `.browser-profile`, writes the full result to `/tmp/jh/<script>.out` and prints only
the first N chars. One instance at a time (close the MCP browser first). `--var` sets `window.<name>` on every page
(queues survive navigation); scripts read it with `await page.evaluate(() => window.__x)`. `ME` (profile) and `REPO` are
available in every script. Use `--show` only for CAPTCHAs.

---

## 6. Keep improving

Whenever something is slow, breaks or needs manual work, note it in `IMPROVEMENTS.md` (gitignored, personal) and fix it
when you can. Generic fixes (a portal changed its form) go into the committed scripts — never with personal values.
Before any commit: `python3 -m jobhunt privacy-check`.
