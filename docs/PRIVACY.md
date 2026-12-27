# Privacy

## What stays on your machine (never in git)
Everything personal: `data/` (answers, preferences, rules, job DB, outreach, generated profile), `resume/` (your resumes,
every tailored and submitted PDF), `Applications.xlsx`, `.browser-profile/` (portal logins), `IMPROVEMENTS.md`,
interview prep notes, and any generated script that embeds your profile (`*.gen.js`, `research/run/`).

## How it is enforced
1. **Allow-list `.gitignore`**: the first rule ignores everything (`/*`); only code, templates and docs are re-included.
   A new file is private until someone deliberately adds a `!` line for it.
2. **No personal values in code**: browser scripts read your details from `data/me.json` (generated, gitignored) through
   `ME`; Python reads `data/answers.json` / `resume/master.json`.
3. **Pre-commit hook**: `python3 -m jobhunt privacy-check --staged` runs on every commit (installed by `init`, or
   `python3 -m jobhunt privacy-check --install-hook`). It blocks the commit if a staged file contains any value from your
   profile (name, email, phone, address, date of birth, school, links...), anything in `data/private_terms.txt`,
   a home-directory path, a personal email address or a mobile number.
4. **Passwords** only in the OS keychain; Gmail tokens in `~/.jobhunt-gmail/` (outside the repo, read-only scope).

Run `python3 -m jobhunt privacy-check` (all tracked + untracked-but-not-ignored files) before pushing.

## What leaves your machine
Only what an application needs, sent to the portal you apply on (your resume and answers). Searches go to job boards.
The AI assistant you use sees the files it reads; check its own data policy.
