# Configuration reference

Everything personal lives in `data/` and `resume/` (gitignored). `python3 -m jobhunt init` creates them from `templates/`.
After editing `data/answers.json` or `resume/master.json`, run `python3 -m jobhunt build`.

**Your answers, not the author's.** Every value a form needs (notice period, salary, relocation, office work, screening
style, legal answers, diversity answers, field of study) comes from `data/answers.json`. Change it there, run
`python3 -m jobhunt build`, and the answer engine, the one-call autofill and every portal script use the new value. No
script hardcodes a personal answer; if you find one, it's a bug.

## data/my_rules.md
Your rules in plain language (which companies, salary rule, screening style, limits). The AI reads it after AGENTS.md
and it wins on any conflict. Add dated lines as you decide things ("2027-01-10: skip company X").

## data/answers.json — form answers
| Key | Meaning |
|---|---|
| `personal` | name, email, phone (+ `phone_country_code`), `current_city`, state, country, address, `permanent_address` / `permanent_postal_code` (for forms that need a full address), `date_of_birth` (YYYY-MM-DD), links |
| `work` | `current_company`, `current_title`, `total_experience_years`, `current_ctc_lpa`, `expected_ctc_lpa`, `expected_ctc_big_lpa` (ask at companies tagged `bigtech`; empty = same), `expected_ctc_rule` (text the AI follows per company type), `notice_period_days` (0 = immediate; 30/45/60/90 work everywhere: answers, autofill, Naukri/Hirist/Workday scripts, final-page check), `preferred_locations`, `willing_to_relocate`, `open_to_hybrid_onsite`, `product_company` (Naukri "product/service company" questions) |
| `screening` | `style`: `pass` (default: Yes to skill/tool questions, years = what the question or JD asks, never below `min_skill_years`) or `truthful` (skill questions left to you/the AI to answer from the resume, years = your real total). `min_skill_years`: empty = your total experience |
| `education` | `degree`, `major`, `school`, `start`/`end` (YYYY-MM), `cgpa`, `percentage`, `graduation_year`, `field_of_study_search` (Workday field-of-study search order when your exact major isn't listed), `field_of_study_avoid` (regex of near-miss majors never to pick) |
| `eligibility` | `authorized_to_work_in_india`, `requires_visa_sponsorship`, `holds_passport`, ex-employee, `related_to_employee`, `background_check_consent` (always truthful; every script reads these) |
| `eeo` | voluntary diversity answers (default "Prefer not to say"); with `personal.gender` / `personal.pronouns` they drive gender, pronoun, race, disability and veteran dropdowns |
| `salary_unit` | `LPA` (India). Other countries: keep numbers in your unit and edit the wording in `jobhunt/answers.py` |
| `title_fixes` | `{"old title regex": "current title"}` — fixes stale titles that portals carry over from your last application |
| `autofill_wrong` | regex of stale values portal autofill puts in (old city, old employer in current-job fields, wrong field of study) |
| `learned` | questions answered once and reused: `{question, answer, portal, company, date}` |

## data/preferences.json — what to search
| Key | Meaning |
|---|---|
| `field` | pack name (`software`, `accounting`, `generic`, ...) |
| `role` | comma-separated target titles (synonyms expand for software) |
| `location`, `location_priority` | country/region, then city tiers in priority order: `[["hyderabad","secunderabad"],["bangalore","bengaluru"],["remote"]]` |
| `level` | `entry` / `mid` / `senior` |
| `max_required_years` | jobs asking more years are dropped (reads the JD) |
| `preferred_years` | ranked first |
| `exclude` | title words to drop (`manager, intern, ...`) |
| `exclude_companies` | never applied to automatically |
| `server_keywords` | broad keywords for boards that search server-side (Workday) |
| `naukri_keywords`, `naukri_skip_companies` | Naukri scan keywords; regex of companies to skip (staffing, low payers) |
| `language_filter` | software only: drop JDs naming programming languages outside Java/JS/TS/Python (edit `jobhunt/fit.py` for yours) |
| `infra_last`, `senior_title_filter` | rank pure infra/ops titles last; drop VP/AVP/Director corporate titles |

## data/companies.json — career boards to watch
List of `{name, source, <source config>, tags}`. Add one with `python3 -m jobhunt add <careers URL> --name X --tags a,b`
(auto-detects Workday, Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Oracle, Eightfold). `python3 -m jobhunt verify` checks all.

## data/resume_rules.json — resume rules checked on every render
`exp_bullets`, `proj_bullets`, `projects` (allowed project names), `exp_metrics`/`proj_metrics` (bullets that need a number),
`max_unbacked` (JD tools allowed in Skills without a bullet behind them), optional `lead_verbs`, `cutover`, `core_skills`.
See `templates/resume_rules.example.json` for every key with notes.

## Keyword lexicon (ATS scoring and Skills lines)
| File | Meaning |
|---|---|
| `data/skills.json` | `{canonical term: [exact synonyms]}` — the hard skills the ATS scorer looks for |
| `data/soft_skills.json` | same for soft skills |
| `data/skill_sections.json` | term → Skills line name (must match a `resume/master.json` skills category) |
| `data/skill_categories.json` | term → category used by compose (usually the same) |
| `data/global_jd.txt` | benchmark JD for the field: scores the base resume (`jobhunt master`) |
Build them for a new field with `python3 -m jobhunt lexicon` (docs/NEW_FIELD.md).

## Tracking files
`data/jobs.db` (every job seen + status), `Applications.xlsx` (built from it), `data/action_needed.json` (items for the
Action Needed tab: `{priority, type, what, link, details, added}`), `data/accounts.json` (portals where you have an account),
`data/screened_ids.txt` (portal jobs already looked at), `data/outreach.json` / `data/cold_emails.json` (optional outreach).

## Generated (never edit)
`data/me.json`, `jobhunt/browser/autofill.gen.js`, `jobhunt/browser/autofill_page.js`, `research/*.gen.js`, `research/run/wd_*.js`.
