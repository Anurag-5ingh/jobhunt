# Portal playbooks

General rules for every portal: sign in if an account exists (keychain password; on failure try `jobhunt-portals-alt`
once, then ask the user), create an account only when none exists, never edit the saved profile, upload the tailored PDF,
review the final page (`review_dump.js` + `research/review_check.py`), submit, then `jobhunt mark applied`.
Run scripts with `node research/pw.js <script> [--goto URL] [--var k=<json>]`; results land in `/tmp/jh/<script>.out`.

## Naukri (India)
- **Invites (NVites)** first: `node research/pw.js research/run/nk_nvites.js --max 0` and apply to the ones that fit.
- **Scan**: `research/nk_scan.js` with `__nk=$(python3 research/nk_scan_urls.py [--age 1] [--cities 3] [--roles 4])`;
  recommended jobs: `research/run/nk_reco.js`. New jobs only: `python3 research/jh_new.py /tmp/jh/<scan>.out`.
- **JD check**: `node research/pw.js research/nk_jd.js --var "__slugs=$(python3 research/jh_urls.py slugs <ids>)"`
  (one line per job: Apply or external, years, flags, keywords).
- **Apply** (in-site): `python3 research/nk_batch_build.py` once, then
  `node research/pw.js research/nk_batch.gen.js --var "__nkQueue=$(python3 research/jh_urls.py nk <ids>)"`.
  The recruiter chatbot is answered by `jobhunt/browser/naukri_chat.js` (profile-driven); an `ASK` result needs a manual answer.
- **External-apply jobs**: `research/run/nk_ext_urls.js` with `__extSlugs` gives the company URLs; apply there.
- **Record**: `python3 research/naukri_record.py <id> "Company" "Title" "Location" <url> ["note"]`.
- Profile activity (recruiter views/downloads, read-only): `research/naukri_activity.js` → `python3 research/profile_activity.py naukri`.

## Hirist (India, tech)
`research/hr_search.js` → `jh_new.py` → `python3 research/hr_batch_build.py` →
`research/hr_batch.gen.js --var "__hrQueue=$(python3 research/jh_urls.py hr <ids>)" --var '__hrExp="<expected LPA>"'`.

## Instahyre (India)
`research/ih_matches.js` lists matches; prefer recruiter invites over bulk applies. Apply: `research/ih_apply.js`
with `__ihQueue=["job-...-slug/"]`. Record with `naukri_record.py`.

## LinkedIn
Read-only account. Find jobs from outside the logged-in browser: `python3 -m jobhunt linkedin` (cookie-free guest
listing, slow random pauses, hard request cap, stops on 429). Open each job in the account as
`https://www.linkedin.com/jobs/view/<id>/` at human pace, judge it with `python3 -m jobhunt linkedin --judge <id> --jd-file F ...`,
and apply: external Apply → company portal; Easy Apply → upload the tailored PDF, answer from answers.json. Never call
LinkedIn APIs from the logged-in browser, never bulk-scroll, connect, message or like.

## Workday
- `python3 research/mk_wd.py <name> <job URL> <workspace> <expected INR/year>` → `research/run/wd_<name>.js`
  (fills URL, PDF, role descriptions, profile).
- `bash research/wdfull.sh <name> std|alt [submit]`: signs in (keychain password), "Use My Last Application", uploads the
  PDF, fixes work history/education from the profile, answers questions with the screening rules, stops at Review and
  dumps it to `/tmp/jh/review.txt`. Check with `python3 research/review_check.py <workspace>`, then run again with `submit`.
- Verification codes: Gmail `from:workday.com newer_than:1h`. Sessions expire after idle hours: reopen the draft via
  Candidate Home → Continue Application.

## Greenhouse
Mostly one page. Upload the PDF, run `jobhunt/browser/autofill.gen.js`, answer custom questions (comboboxes:
`input[role=combobox]`, type then pick the option), EEO = answers.json `eeo`, submit.

## Lever
`research/run/lever1.js`: upload + autofill + submit. Custom questions are labelled only by their option text; read the
`.application-question` text first.

## SmartRecruiters
"I'm interested" → one-click flow: fill the text boxes, run the fill script from `python3 research/sr_scripts.py <workspace>`,
upload the resume through the file chooser, screening page (notice + privacy checkbox), Submit.

## Keka
`research/run/keka_apply.js` ("Apply Now"). Text CAPTCHA: the script screenshots it to `/tmp/jh/captcha.png`; read it and
write the answer to `/tmp/jh/captcha.txt`. Keka's resume parser can put wrong work data in the form: overwrite it from the profile.

## Oracle Candidate Experience
Email + one-time code from Gmail; application status under "Manage profile" → My profile.

## Phenom (e.g. some large IT companies)
Open the apply-link href directly, remove the chatbot overlay, accept the alert, set State after Country, 3 steps, Submit.

## Assessments
Never skip a job because it has a test. Apply, then `python3 -m jobhunt mark assessment <uid> --action "<test URL> | <steps, deadline>"`
and tell the user; it appears in the Action Needed tab. The user sets the status back to applied when done.
