# Resume: format, tailoring, ATS

## resume/master.json — the one source of truth

```json
{
  "name": "Full Name", "headline": "Job Title", "summary": "",
  "contact": {"email": "...", "phone": "+91-...", "links": [{"label": "LinkedIn", "url": "..."}]},
  "experience": [{"company": "...", "title": "...", "start": "Jan 2024", "end": "Present", "location": "",
                  "bullets": ["...", "..."]}],
  "projects": [{"name": "...", "url": "...", "start": "...", "end": "...", "bullets": ["..."]}],
  "skills": [{"category": "Languages", "items": ["..."]}],
  "education": [{"school": "...", "degree": "...", "start": "Aug 2018", "end": "Jun 2022", "location": "..."}],
  "achievements": ["..."], "skills_bank": {"items": []}, "bold_terms": ["..."]
}
```

`templates/master.example.json` is a complete example. When converting a user's resume (AI: do this in setup step 2):
- Copy employers, titles, dates, degrees exactly. **Never invent or inflate them.**
- Bullets: start with an action verb, follow "did X, measured by Y, by doing Z", keep the user's real numbers, 190–225
  characters each (renders to 1.5–2 lines). Wrap 1–2 key terms or numbers in `**bold**`.
- Skills lines: name them for the field (software: Languages, Frameworks, Tools, Platforms; accounting: Accounting,
  Tax & Compliance, Software, Certifications). Concrete skills only, no buzzwords. Each line must fit on one line.
- Set `data/resume_rules.json` to match (bullets per job, allowed project names).
- Render: `python3 -m jobhunt master` → `resume/master/<Name>_Resume.pdf`. It must be exactly one page with every rule OK.

## Tailoring per job

```bash
python3 -m jobhunt compose <job uid | job URL | --jd-file jd.txt --company C --title T --location L>
```

- Creates `resume/tailored/<company>-<title>/` (jd.txt, resume.json, PDF, report.txt).
- Per bullet slot it picks, from `data/bullet_bank.json`, the approved wording that covers the most JD keywords.
  The bank holds every variant of each bullet from master.json and from earlier tailored resumes, so a new JD
  mixes the best variants. Rebuild with `python3 -m jobhunt bank`.
- Skills: every JD skill your bullets or master Skills back, plus at most `max_unbacked` JD tools nothing backs.
- Prints the ATS score (target 90, minimum 80), skills added that aren't on master.json (tell the user), and any rule FAIL.
- Hand edits: edit `resume.json`, then `python3 -m jobhunt render <workspace>`. New wording joins the bank after `mark applied`.

## ATS score (jobhunt/ats.py)

Scores the text extracted from the rendered PDF (what a real ATS parses): hard skills 50, soft skills 10, title 15,
years 15, education 10, plus parse checks. Keywords match literally plus the exact synonyms in `data/skills.json`.
Improve a low score only with words that are true of the work: name the JD's tools inside bullets where they were really
used, use the JD's title wording, add backed skills to the Skills lines.

## Rules (jobhunt/rules.py, data/resume_rules.json)
One page, no big gap at the bottom; N bullets per job (default 5) of 1.5–2 lines; only the listed projects; numbers in
most bullets; header, titles, dates, education and achievements never change per job (pinned from master.json);
Skills line names fixed; each Skills line one line.
