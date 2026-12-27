# Using jobhunt for a new field

Ready packs: `software`, `accounting`. For anything else (nursing, design, sales, HR, mechanical...) start from `generic`.

## 1. Init with the generic pack
`python3 -m jobhunt init --field generic` (or pick the closest pack and edit it).
The generic pack turns the software-only filters off (`language_filter`, `infra_last`) and has an empty keyword list.

## 2. Collect real job descriptions
Save 20–40 recent JDs for the target role as plain `.txt` files in a folder (e.g. `~/jds/`). The AI can collect them:
search Naukri/LinkedIn for the role, open each posting, save the description text.

## 3. Build the keyword list
```bash
python3 -m jobhunt lexicon --jds ~/jds          # -> data/lexicon_candidates.json
```
Open `data/lexicon_candidates.json`. For each term: `keep: false` for generic phrases ("fast paced", "team player"),
keep concrete skills, tools, software, certifications, regulations; add `aliases` (exact synonyms: "GST" ↔ "goods and services tax");
set `section` to one of your resume's Skills line names. Then:
```bash
python3 -m jobhunt lexicon --accept data/lexicon_candidates.json
```
Add soft skills to `data/soft_skills.json` the same way if the field values different ones.

## 4. Benchmark JD and search keywords
- `data/global_jd.txt`: a short JD made of the requirements that appear in most of the collected JDs. `jobhunt master`
  scores your base resume against it.
- `data/preferences.json`: `role` (titles), `naukri_keywords`, `exclude` (titles to skip), `max_required_years`.
- `data/companies.json`: add employers' career boards with `python3 -m jobhunt add <careers URL> --name X`.

## 5. Resume Skills lines
Name the `resume/master.json` skills categories for the field and keep `data/skill_sections.json` values in sync.

## 6. Share the pack (optional)
Copy your `data/{skills,soft_skills,skill_sections,skill_categories,companies}.json`, `global_jd.txt` and a scrubbed
`preferences.json` into `templates/fields/<field>/` and open a pull request. Run `python3 -m jobhunt privacy-check` first.
