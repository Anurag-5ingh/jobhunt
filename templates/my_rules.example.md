# My job-hunt rules (personal, gitignored)

`python3 -m jobhunt init` copies this file to `data/my_rules.md`. The AI reads it on top of AGENTS.md (CLAUDE.md imports both).
**Anything written here overrides AGENTS.md.** Edit freely and add dated rules as you go ("2027-01-05: skip company X").

## Hard limits (the AI must never break these)
- LinkedIn: read-only. Open job pages and click Apply / Easy Apply only. Never edit the profile, connect, message, post, like or follow.
- Gmail: read-only. Search and read (verification codes, confirmations, interview mails). Never send, reply, draft, delete or label,
  unless I explicitly say "send this mail".
- Job portals: only fill and submit the application form (and create an account when none exists). Never edit my saved profile,
  settings, password, email or notification preferences. Never withdraw or delete applications.
- Google / Apple / Microsoft accounts: never change anything.
- When unsure whether a click changes something outside the application, don't click: ask me.

## Who I am
- Field: <software | accounting | ...>. Target titles: <...>.
- Experience: <N> years. Skip jobs that ask for more than <N+1> years.
- Location: I live in <city>. Priority: <city 1> > <city 2> > remote. Open to relocate: <yes/no>.

## Which jobs
- Companies: <e.g. recognised companies that can pay my expected salary; skip staffing agencies and unknown small firms>.
- Never apply to: <companies>.
- Titles to skip: <e.g. manager, lead, intern>.

## Screening answers
- Salary: current <X> LPA, expected <Y> LPA (<rule for bigger companies>). Notice period: <N> days.
- Skill/experience questions: <e.g. "answer what the recruiter expects: Yes; years = what the JD asks, never below my total">.
- Always truthful: employers, titles, dates, degrees, grades, visa/work authorisation, ex-employee, relatives.

## Resume
- Base resume: resume/master.json. Per job, change only bullet wording and the Skills items; never invent employers,
  titles, dates or degrees. ATS target 90, minimum 80.

## Volume and pace
- Apply only when I ask. Stop at the number I ask for. Newest posts first.
- Batch size per run: <e.g. 10-15>.

## Outreach
- Cold emails / DMs only when I explicitly say so for that person.
