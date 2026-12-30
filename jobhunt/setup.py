"""Onboarding and maintenance commands: init, build, doctor, privacy-check, lexicon.

  python3 -m jobhunt init [--field software|accounting|generic] [--answers my_setup.json] [--resume my.pdf] [--yes]
  python3 -m jobhunt build            # data/me.json + every generated browser script (re-run after editing answers.json)
  python3 -m jobhunt doctor           # checks the setup and prints what is missing
  python3 -m jobhunt privacy-check [--staged | files...]   # blocks commits that contain personal values
  python3 -m jobhunt lexicon [--jds DIR] [--top 120] [--accept FILE]   # ATS keyword list for a new field

`init` never overwrites an existing personal file: re-running it only fills what is missing.
"""
from __future__ import annotations

import getpass
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA, TPL = ROOT / "data", ROOT / "templates"
KEYCHAIN_SERVICE = "jobhunt-portals"


# --------------------------------------------------------------------------- helpers
def _ask(q: str, default: str = "", yes: bool = False) -> str:
    if yes or not sys.stdin.isatty():
        return default
    v = input(f"{q}{f' [{default}]' if default else ''}: ").strip()
    return v or default


def _copy_if_missing(src: Path, dst: Path, log: list) -> bool:
    if dst.exists():
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(src, dst)
    log.append(f"created {dst.relative_to(ROOT)}")
    return True


def _load(p: Path, default=None):
    return json.loads(p.read_text()) if p.exists() else default


def _save(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n")


def fields() -> list:
    return sorted(d.name for d in (TPL / "fields").iterdir() if d.is_dir())


# --------------------------------------------------------------------------- init
QUESTIONS = [  # (key in the setup answers, prompt, default)
    ("first_name", "First name", ""), ("last_name", "Last name", ""), ("email", "Email (used for every portal account)", ""),
    ("phone_country_code", "Phone country code", "+91"), ("phone", "Phone (digits only)", ""),
    ("current_city", "Current city", ""), ("state", "State", ""), ("country", "Country", "India"),
    ("linkedin", "LinkedIn URL", ""), ("github", "GitHub / portfolio URL (optional)", ""),
    ("roles", "Target job titles, comma-separated (e.g. 'accountant, accounts executive')", ""),
    ("locations", "Cities in priority order, comma-separated (e.g. 'hyderabad, bangalore, remote')", ""),
    ("total_experience_years", "Total years of experience", ""), ("max_required_years", "Skip jobs asking more than N years", ""),
    ("current_company", "Current / last company", ""), ("current_title", "Current / last job title", ""),
    ("current_ctc_lpa", "Current salary (LPA)", ""), ("expected_ctc_lpa", "Expected salary (LPA)", ""),
    ("notice_period_days", "Notice period in days (0 = immediate, e.g. 30, 45, 60, 90)", "0"),
    ("expected_ctc_big_lpa", "Expected salary at big-tech companies, LPA (Enter = same as above)", ""),
    ("willing_to_relocate", "Willing to relocate? (yes/no)", "yes"),
    ("open_to_hybrid_onsite", "OK with hybrid / office work? (yes/no)", "yes"),
    ("screening_style", "Screening answers: 'pass' (Yes to skill questions, years = what the job asks) or 'truthful' (only what your resume shows)", "pass"),
    ("degree", "Degree (e.g. B.Com, B.Tech)", ""), ("major", "Major / field of study", ""), ("school", "College", ""),
    ("graduation_year", "Graduation year", ""),
]


def init(field: str = "", answers_file: str = "", resume: str = "", yes: bool = False) -> None:
    log = []
    given = _load(Path(answers_file), {}) if answers_file else {}
    print("== jobhunt setup ==  (Enter keeps the [default]; re-run any time, nothing existing is overwritten)\n")
    field = field or given.get("field") or _ask(f"Field ({' / '.join(fields())})", "generic", yes)
    if field not in fields():
        print(f"no field pack '{field}': using 'generic' (build its keyword list later with `python3 -m jobhunt lexicon`)")
        field = "generic"
    v = {k: str(given.get(k, "")) or _ask(q, d, yes) for k, q, d in QUESTIONS}

    # 1. field pack: lexicon, Skills lines, companies, benchmark JD, preferences
    for f in sorted((TPL / "fields" / field).iterdir()):
        _copy_if_missing(f, DATA / f.name, log)
    # 2. empty state files (tracker inputs, accounts, outreach...)
    for f in sorted((TPL / "state").iterdir()):
        _copy_if_missing(f, DATA / f.name, log)
    _copy_if_missing(TPL / "resume_rules.example.json", DATA / "resume_rules.json", log)
    _copy_if_missing(TPL / "outreach_template.md", DATA / "outreach_template.md", log)
    _copy_if_missing(TPL / "my_rules.example.md", DATA / "my_rules.md", log)

    # 3. answers.json (form answers)
    ans_path = DATA / "answers.json"
    new = not ans_path.exists()
    a = _load(ans_path) or _load(TPL / "answers.example.json")
    num = lambda x: float(x) if re.fullmatch(r"\d+(\.\d+)?", x or "") else None
    pe, w, ed = a["personal"], a["work"], a["education"]
    for k in ("first_name", "last_name", "email", "phone_country_code", "phone", "current_city", "state", "country", "linkedin", "github"):
        if v.get(k) and not pe.get(k):
            pe[k] = v[k]
    for k in ("current_company", "current_title"):
        if v.get(k) and not w.get(k):
            w[k] = v[k]
    for k in ("total_experience_years", "current_ctc_lpa", "notice_period_days"):
        if num(v.get(k)) is not None and (w.get(k) in (None, "") or (new and k == "notice_period_days")):  # template default is 0
            w[k] = num(v[k]) if "." in v[k] else int(num(v[k]))
    if v.get("expected_ctc_lpa") and not w.get("expected_ctc_lpa"):
        w["expected_ctc_lpa"] = v["expected_ctc_lpa"]
    if num(v.get("expected_ctc_big_lpa")) is not None and w.get("expected_ctc_big_lpa") in (None, ""):
        w["expected_ctc_big_lpa"] = num(v["expected_ctc_big_lpa"])
    yes_no = lambda x: str(x).strip().lower() in ("y", "yes", "true", "1")
    for k in ("willing_to_relocate", "open_to_hybrid_onsite"):  # template defaults are true: a new file takes the answer
        if v.get(k) and (new or w.get(k) is None):
            w[k] = yes_no(v[k])
    if v.get("screening_style") in ("pass", "truthful") and (new or not (a.get("screening") or {}).get("style")):
        a.setdefault("screening", {})["style"] = v["screening_style"]
    if v.get("locations") and not w.get("preferred_locations"):
        w["preferred_locations"] = [x.strip().title() for x in v["locations"].split(",") if x.strip()]
    for k in ("degree", "major", "school"):
        if v.get(k) and not ed.get(k):
            ed[k] = v[k]
    if v.get("graduation_year") and not ed.get("graduation_year"):
        ed["graduation_year"] = int(v["graduation_year"])
    a.setdefault("login", {})["email"] = pe.get("email", "")
    _save(ans_path, a)
    log.append(("created" if new else "updated") + " data/answers.json")

    # 4. preferences: roles, location priority, years
    pp = DATA / "preferences.json"
    p = _load(pp, {})
    if v.get("roles") and not p.get("role"):
        p["role"] = v["roles"]
    if v.get("roles") and not p.get("naukri_keywords"):
        p["naukri_keywords"] = [r.strip() for r in v["roles"].split(",") if r.strip()][:5]
    if v.get("locations") and (new or not p.get("location_priority")):
        p["location_priority"] = [[x.strip().lower()] for x in v["locations"].split(",") if x.strip()]
    if num(v.get("max_required_years")) is not None:
        p["max_required_years"] = int(num(v["max_required_years"]))
    _save(pp, p)

    # 5. resume: keep the original, extract its text for the AI to turn into resume/master.json
    if resume or given.get("resume"):
        src = Path(resume or given["resume"]).expanduser()
        if src.exists():
            dst = ROOT / "resume" / "original" / src.name
            if not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(src, dst)
                log.append(f"copied resume to {dst.relative_to(ROOT)}")
            try:
                from .pdftext import extract
                x = extract(dst)
                links = "\n".join(f"LINK: {l}" for l in x.get("links", []) if isinstance(l, str)) if x.get("links") else ""
                (dst.with_suffix(".txt")).write_text(x["text"] + ("\n\n" + links if links else ""))
                log.append(f"resume text -> {dst.with_suffix('.txt').relative_to(ROOT)}")
            except Exception as e:  # non-macOS: the AI reads the PDF directly
                log.append(f"resume text not extracted ({e.__class__.__name__}); the AI can read the PDF itself")
        else:
            log.append(f"resume not found: {src}")
    master = ROOT / "resume" / "master.json"
    if not master.exists():
        m = _load(TPL / "master.example.json")
        m["name"] = f"{pe.get('first_name', '')} {pe.get('last_name', '')}".strip() or m["name"]
        m["contact"].update({"email": pe.get("email", ""), "phone": f"{pe.get('phone_country_code', '')}-{pe.get('phone', '')}".strip("-")})
        m["contact"]["links"] = [l for l in ({"label": "LinkedIn", "url": pe.get("linkedin", "")}, {"label": "Github", "url": pe.get("github", "")}) if l["url"]]
        m["_TODO"] = ("PLACEHOLDER CONTENT from templates/master.example.json. Rewrite experience/projects/skills/education from the "
                      "user's real resume (resume/original/*.txt) following docs/RESUME.md, then delete this key.")
        _save(master, m)
        log.append("created resume/master.json (PLACEHOLDER: the AI must rewrite it from the real resume; see docs/RESUME.md)")

    # 6. portal password in the macOS Keychain (never in a file)
    if platform.system() == "Darwin" and pe.get("email") and not yes and sys.stdin.isatty():
        have = subprocess.run(["security", "find-generic-password", "-a", pe["email"], "-s", KEYCHAIN_SERVICE],
                              capture_output=True).returncode == 0
        if not have and _ask("Store one password for new job-portal accounts in the macOS Keychain now? (y/n)", "y").lower().startswith("y"):
            pw = getpass.getpass("Portal password (hidden): ")
            if pw:
                subprocess.run(["security", "add-generic-password", "-a", pe["email"], "-s", KEYCHAIN_SERVICE, "-w", pw], check=False)
                log.append(f"Keychain: saved service '{KEYCHAIN_SERVICE}' for {pe['email']}")

    for d in ("resume/tailored", "resume/applied", "results"):
        (ROOT / d).mkdir(parents=True, exist_ok=True)
    build(quiet=True)
    install_hook(quiet=True)
    print("\n".join("  " + x for x in log))
    print("\nNext:\n  1. Ask your AI assistant: \"read AGENTS.md and finish my setup\" (it converts your resume into resume/master.json)."
          "\n  2. Connect Gmail (read-only): docs/GMAIL.md\n  3. Log in to job portals once in the automation browser: docs/SETUP.md#browser"
          "\n  4. python3 -m jobhunt doctor")


# --------------------------------------------------------------------------- build
def build(quiet: bool = False) -> list:
    """Regenerate everything derived from the personal files: data/me.json, autofill scripts, batch scripts."""
    from .profile import write_me
    out = []
    if (DATA / "answers.json").exists():
        out.append(str(write_me().relative_to(ROOT)))
    for script in ("research/mk_autofill.py", "research/nk_batch_build.py", "research/hr_batch_build.py"):
        if (ROOT / script).exists() and (DATA / "answers.json").exists():
            r = subprocess.run([sys.executable, script], cwd=ROOT, capture_output=True, text=True)
            out.append(f"{script}: {'ok' if r.returncode == 0 else 'FAILED ' + r.stderr.strip()[-200:]}")
    # profile-filled copies of every browser script that reads ME/REPO, for MCP browsers (no pw.js globals there)
    if (DATA / "answers.json").exists():
        from .profile import inject
        gen = ROOT / "jobhunt" / "browser" / "gen"
        gen.mkdir(exist_ok=True)
        n = 0
        for f in list((ROOT / "jobhunt" / "browser").glob("*.js")) + list((ROOT / "research").glob("*.js")) + list((ROOT / "research" / "run").glob("*.js")):
            t = f.read_text(errors="ignore")
            if "/*ME*/" in t or "/*REPO*/" in t or "globalThis.REPO" in t:
                t = inject(t).replace("(globalThis.REPO || '.')", json.dumps(str(ROOT)))
                (gen / f.name).write_text(t)
                n += 1
        out.append(f"jobhunt/browser/gen/: {n} profile-filled scripts (use these from an MCP browser)")
    if not quiet:
        print("\n".join(out) or "nothing to build (run `python3 -m jobhunt init` first)")
    return out


# --------------------------------------------------------------------------- base resume
def render_master() -> None:
    """resume/master/ = resume/master.json rendered and scored against data/global_jd.txt (the field benchmark JD)."""
    from .tailor import render, report
    d = ROOT / "resume" / "master"
    d.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "resume" / "master.json", d / "resume.json")
    if (DATA / "global_jd.txt").exists():
        shutil.copy(DATA / "global_jd.txt", d / "jd.txt")
    if not (d / "job.json").exists():
        m = _load(ROOT / "resume" / "master.json", {})
        _save(d / "job.json", {"uid": "master", "company": "Benchmark", "title": m.get("headline", ""), "location": "", "url": ""})
    pdf, pages = render(d)
    print(report(d))
    print(f"\nPDF: {pdf} ({pages} page{'s' if pages != 1 else ''})")


# --------------------------------------------------------------------------- doctor
def doctor() -> int:
    ok = lambda b, msg, fix="": print(("  OK   " if b else "  TODO ") + msg + ("" if b or not fix else f"\n         -> {fix}")) or b
    bad = 0
    print("== jobhunt doctor ==")
    bad += not ok(sys.version_info >= (3, 9), f"python {platform.python_version()} (3.9+ needed)")
    bad += not ok(shutil.which("node") is not None, "node installed", "install Node.js 18+ (https://nodejs.org)")
    npx = Path.home() / ".npm" / "_npx"
    has_pw = npx.exists() and any((d / "node_modules" / "playwright").exists() for d in npx.iterdir())
    bad += not ok(has_pw, "playwright available for research/pw.js", "npx -y @playwright/mcp@latest --help  (or run the Playwright MCP once)")
    from .resume import _chrome
    try:
        bad += not ok(bool(_chrome()), "Chrome/Chromium found (PDF rendering + browser automation)")
    except Exception:
        bad += not ok(False, "Chrome/Chromium found", "install Google Chrome")
    bad += not ok(platform.system() == "Darwin", f"OS {platform.system()} (macOS: Keychain + PDF text extraction)",
                  "Linux/Windows: store the portal password in an env var JOBHUNT_PW instead of the Keychain; see docs/SETUP.md")
    for f in ("answers.json", "preferences.json", "skills.json", "companies.json", "resume_rules.json", "my_rules.md"):
        bad += not ok((DATA / f).exists(), f"data/{f}", "python3 -m jobhunt init")
    m = _load(ROOT / "resume" / "master.json")
    bad += not ok(bool(m), "resume/master.json", "python3 -m jobhunt init --resume <your.pdf>")
    if m:
        bad += not ok("_TODO" not in m, "resume/master.json is your real resume (no _TODO placeholder)",
                      "ask the AI: convert resume/original/*.txt into resume/master.json (docs/RESUME.md)")
    a = _load(DATA / "answers.json", {})
    missing = [k for k in ("first_name", "last_name", "email", "phone", "current_city") if not a.get("personal", {}).get(k)]
    bad += not ok(not missing, "answers.json personal details" + (f" (missing: {', '.join(missing)})" if missing else ""), "edit data/answers.json")
    bad += not ok((DATA / "me.json").exists(), "data/me.json (generated profile)", "python3 -m jobhunt build")
    email = a.get("personal", {}).get("email", "")
    if platform.system() == "Darwin" and email:
        kc = subprocess.run(["security", "find-generic-password", "-a", email, "-s", KEYCHAIN_SERVICE], capture_output=True).returncode == 0
        bad += not ok(kc, f"Keychain password '{KEYCHAIN_SERVICE}' for {email}",
                      f"security add-generic-password -a {email} -s {KEYCHAIN_SERVICE} -w")
    gm = [Path(os.environ.get("JOBHUNT_GMAIL_DIR", "~/.jobhunt-gmail")).expanduser(), Path.home() / ".gmail-mcp"]
    bad += not ok(any((d / "credentials.json").exists() for d in gm), "Gmail read access (~/.jobhunt-gmail/credentials.json)",
                  "docs/GMAIL.md, then: python3 -I research/gmail_read.py auth")
    bad += not ok((ROOT / ".browser-profile").exists(), "automation browser profile (.browser-profile/)", "docs/SETUP.md#browser")
    hook = ROOT / ".git" / "hooks" / "pre-commit"
    if (ROOT / ".git").exists():
        bad += not ok(hook.exists() and "privacy-check" in hook.read_text(), "git pre-commit privacy hook", "python3 -m jobhunt privacy-check --install-hook")
    print(f"\n{'all good' if not bad else f'{bad} item(s) to do'}")
    return bad


# --------------------------------------------------------------------------- privacy
HOOK = """#!/bin/sh
# installed by `python3 -m jobhunt privacy-check --install-hook`: blocks commits that contain personal data
PY="{python}"; [ -x "$PY" ] || PY=python3
cd "$(git rev-parse --show-toplevel)" && "$PY" -m jobhunt privacy-check --staged
"""
GENERIC_LEAKS = [  # personal-looking things that should never be committed, whoever the user is
    (re.compile(r"/Users/[A-Za-z0-9._-]+/|/home/[A-Za-z0-9._-]+/"), "absolute home path"),
    (re.compile(r"\b[\w.+-]+@(?:gmail|yahoo|outlook|hotmail|icloud)\.com\b"), "personal email address"),
    (re.compile(r"(?<![\d.])(?:\+91[-\s]?)?[6-9]\d{9}(?!\d)"), "Indian mobile number"),
]
ALLOWED_EMAILS = {"alex@example.com", "noreply@anthropic.com"}


def install_hook(quiet: bool = False) -> None:
    if not (ROOT / ".git").exists():
        return
    h = ROOT / ".git" / "hooks" / "pre-commit"
    h.parent.mkdir(parents=True, exist_ok=True)
    h.write_text(HOOK.format(python=os.path.realpath(sys.executable)))
    h.chmod(0o755)
    if not quiet:
        print(f"installed {h.relative_to(ROOT)}")


def privacy_check(files: list | None = None, staged: bool = False) -> int:
    """Exit 1 if any file (default: every git-tracked + staged file) contains a personal value from data/answers.json,
    resume/master.json, data/private_terms.txt, or a generic leak (home path, personal email, mobile number)."""
    from .profile import private_strings
    if staged:
        files = subprocess.run(["git", "diff", "--cached", "--name-only", "--diff-filter=ACM"], cwd=ROOT,
                               capture_output=True, text=True).stdout.split()
    elif not files:
        files = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
                               capture_output=True, text=True).stdout.split()
    secrets = [s for s in private_strings() if s.lower() not in {"india", "linkedin", "github"}]
    hits = []
    for f in files:
        p = ROOT / f
        if not p.is_file() or p.stat().st_size > 2_000_000:
            continue
        try:
            text = p.read_text(errors="ignore")
        except Exception:
            continue
        low = text.lower()
        for s in secrets:
            if s.lower() in low:
                hits.append((f, "personal value", s[:3] + "***"))
        for rx, what in GENERIC_LEAKS:
            for m in rx.finditer(text):
                if m.group(0).lower() in ALLOWED_EMAILS or "9000000000" in m.group(0):
                    continue
                hits.append((f, what, m.group(0)[:4] + "***"))
                break
    for f, what, s in hits:
        print(f"BLOCKED {f}: {what} ({s})")
    if hits:
        print(f"\nprivacy-check: {len(hits)} problem(s). Remove them, or gitignore the file. Never commit personal data.")
        return 1
    print(f"privacy-check: OK ({len(files)} files, {len(secrets)} personal values checked)")
    return 0


# --------------------------------------------------------------------------- lexicon
_STOP = set("""a an and are as at be been by can for from has have in into is it its of on or our that the their this to was
we were will with you your who what which when where how all any each more most other some such than too very also may must
should would could role job work team teams company candidate candidates experience years year ability strong good excellent
knowledge understanding skills skill required requirements preferred plus etc including within across using use based
new well able responsibilities responsible key day per least related relevant ensure provide support working field
opportunity apply looking join us please equal employer""".split())


def lexicon(jd_dir: str = "", top: int = 120, accept: str = "") -> None:
    """Candidate ATS keywords for a new field: the 1-3 word phrases that appear in the most JDs.
    Writes data/lexicon_candidates.json ({term: [aliases], ...} + doc counts). Prune it (the AI or you: keep concrete
    skills/tools/certifications, drop generic words), then `--accept data/lexicon_candidates.json` merges it into
    data/skills.json and, with the "section" of each term, data/skill_sections.json + data/skill_categories.json."""
    if accept:
        cand = _load(Path(accept))
        skills, secs, cats = _load(DATA / "skills.json", {}), _load(DATA / "skill_sections.json", {}), _load(DATA / "skill_categories.json", {})
        n = 0
        for term, info in cand.get("terms", {}).items():
            if not info.get("keep", True):
                continue
            skills.setdefault(term, info.get("aliases", []))
            if info.get("section"):
                secs.setdefault(term, info["section"])
                cats.setdefault(term, info["section"])
            n += 1
        _save(DATA / "skills.json", skills); _save(DATA / "skill_sections.json", secs); _save(DATA / "skill_categories.json", cats)
        print(f"merged {n} terms into data/skills.json (+ skill_sections/categories where a section was given)")
        return
    files = list(Path(jd_dir).glob("*.txt")) if jd_dir else list((DATA / "jd_cache").glob("*.txt")) + list((DATA / "jd_cache").glob("*.json"))
    files += [] if jd_dir else list((ROOT / "resume" / "tailored").glob("*/jd.txt")) + list((ROOT / "resume" / "applied").glob("*/*/jd.txt"))
    docs = []
    for f in files:
        t = f.read_text(errors="ignore")
        if f.suffix == ".json":
            try:
                t = json.loads(t).get("jd", "") or ""
            except Exception:
                continue
        docs.append(t)
    if not docs:
        print("no JDs found: save 20+ job descriptions of your target role as .txt files in a folder and pass --jds <folder>")
        return
    df = Counter()
    for t in docs:
        words = re.findall(r"[A-Za-z][A-Za-z0-9+#./&-]*", t)
        grams = set()
        for n in (1, 2, 3):
            for i in range(len(words) - n + 1):
                g = words[i:i + n]
                if g[0].lower() in _STOP or g[-1].lower() in _STOP or any(len(x) < 2 for x in g):
                    continue
                if n == 1 and not (g[0][0].isupper() or any(c.isdigit() or c in "+#" for c in g[0])):
                    continue  # single words: only names/acronyms (Tally, GST, SAP, Excel)
                grams.add(" ".join(g))
        df.update(grams)
    known = {k.lower() for k in _load(DATA / "skills.json", {})}
    best = [(g, c) for g, c in df.most_common(top * 4) if c >= max(2, len(docs) // 10) and g.lower() not in known][:top]
    out = {"_doc": "Candidate keywords from " + str(len(docs)) + " JDs. Keep concrete skills/tools/certifications: set keep=false "
                   "on generic phrases, add aliases (exact synonyms) and a section (a resume Skills line name). Then: "
                   "python3 -m jobhunt lexicon --accept data/lexicon_candidates.json",
           "terms": {g: {"docs": c, "keep": True, "aliases": [], "section": ""} for g, c in best}}
    _save(DATA / "lexicon_candidates.json", out)
    print(f"{len(best)} candidates from {len(docs)} JDs -> data/lexicon_candidates.json (top: {', '.join(g for g, _ in best[:15])})")
