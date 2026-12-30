from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .filters import JobFilter
from .models import Company
from .search import COMPANIES_FILE, DB_FILE, fetch_company, load_companies, run_search, save_results
from .sources import REGISTRY
from .store import APPLIED_STAGES, STATUSES, Store


def _age(j) -> str:
    when = j.posted_at
    if not when:
        return "?"
    hours = (datetime.now(timezone.utc) - when).total_seconds() / 3600
    if j.date_precision == "day":
        days = int(hours // 24)
        return "today" if days == 0 else f"{days}d"
    return f"{int(hours)}h" if hours < 48 else f"{int(hours // 24)}d"


def cmd_search(a):
    from .search import load_prefs
    prefs = load_prefs()
    if a.prefs or not (a.role or a.location):  # no role/location given -> search with the user's preferences
        a.role = a.role or prefs.get("role", "")
        a.location = a.location or prefs.get("location", "")
        a.level = a.level or prefs.get("level")
        a.exclude = a.exclude or prefs.get("exclude", "")
    priority = None if a.by_date else prefs.get("location_priority")
    keywords = prefs.get("server_keywords") if a.role == prefs.get("role") else None  # broad words for server-side search
    flt = JobFilter(role=a.role, location=a.location, since=a.since, level=a.level,
                    exclude=a.exclude, include_undated=a.include_undated)
    companies = load_companies(a.company, a.tag, a.source)
    if not a.company:  # user (2026-11-21): FAANG they apply to themselves; -c still searches one on request
        skip = {n.strip().lower() for n in prefs.get("exclude_companies", "").split(",") if n.strip()}
        companies = [c for c in companies if c.name.lower() not in skip]
    if not companies:
        sys.exit("no companies match; see data/companies.json")
    res = None
    if not a.live and a.role == prefs.get("role"):  # the poller fetches exactly the preference search
        from .search import cached_search
        res = cached_search(flt, companies, priority=priority)
    matches, errors, stats = res or run_search(flt, a.role, companies, priority=priority, keywords=keywords)
    if a.hide_seen:
        matches = [m for m in matches if m[1] in (None, "new")]
        # the same role applied via another channel (LinkedIn uid, "OpenGov Inc." vs "OpenGov") is seen too
        import re
        norm = lambda c, t: (re.sub(r"\b(inc|ltd|llc|limited|india|pvt|private)\b|\W", "", c.lower()), t.strip().lower())
        rows = Store(DB_FILE).db.execute("SELECT company, title FROM jobs WHERE status IN (%s)"
                                         % ",".join("?" * len(APPLIED_STAGES)), tuple(APPLIED_STAGES)).fetchall()
        done = {norm(c, t) for c, t in rows}
        matches = [m for m in matches if norm(m[0].company, m[0].title) not in done]
    dropped = 0
    if not a.no_fit and "max_required_years" in prefs:
        from .fit import apply
        from .search import location_tier
        cfgs = {(d["name"], d["source"]): d for d in json.loads(COMPANIES_FILE.read_text())}
        matches, dropped, band = apply(matches, cfgs, prefs["max_required_years"], prefs.get("preferred_years", []))
        matches.sort(key=lambda m: (location_tier(m[0], priority) if priority else 0, band(m)))
    from .search import dedupe, error_summary
    matches, dupes = dedupe(matches)
    path = save_results(matches, {k: v for k, v in vars(a).items() if k != "func"})
    if a.json:
        print(json.dumps([{**j.to_dict(), "status": s} for j, s in matches[:a.limit]], indent=2))
    else:
        for j, s in matches[:a.limit]:
            flag = "" if s in (None, "new") else f" [{s}]"
            yrs = "-" if j.req_years is None else f"{j.req_years}+"
            print(f"{_age(j):>5} | {yrs:>3} | {j.company[:18]:18} | {j.title[:58]:58} | {j.location[:32]:32} | {j.url}{flag}")
    if dropped:
        print(f"\ndropped {dropped} jobs asking for more than {prefs['max_required_years']} years or other languages (C/C++, Go...)", file=sys.stderr)
    if dupes:
        print(f"collapsed {dupes} reposts (same company, title and location)", file=sys.stderr)
    src = f"from the poll {stats['cached_minutes']} min ago" if "cached_minutes" in stats else \
        f"{stats['fetched']} jobs fetched, {stats['new_since_last_run']} never seen before"
    print(f"\n{len(matches)} matches (showing {min(len(matches), a.limit)}) | {stats['companies']} companies, "
          f"{src} | saved {path.name}", file=sys.stderr)
    for line in error_summary(errors, companies):
        print(line, file=sys.stderr)


def cmd_poll(a):
    """Background refresh (launchd every 30 min): fetch the preference search into jobs.db and pre-fetch JDs,
    so `search` with preferences answers from the DB in about a second."""
    from .search import POLL_STATE, ROOT, load_prefs
    plist = Path.home() / "Library" / "LaunchAgents" / "com.jobhunt.poll.plist"
    if a.install or a.uninstall:
        import subprocess
        subprocess.run(["launchctl", "unload", str(plist)], capture_output=True)
        if a.uninstall:
            plist.unlink(missing_ok=True)
            return print(f"removed {plist}")
        plist.parent.mkdir(parents=True, exist_ok=True)
        log = ROOT / "data" / "poll.log"
        plist.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.jobhunt.poll</string>
  <key>ProgramArguments</key><array><string>{sys.executable}</string><string>-m</string><string>jobhunt</string><string>poll</string></array>
  <key>WorkingDirectory</key><string>{ROOT}</string>
  <key>StartInterval</key><integer>{a.every * 60}</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>{log}</string>
  <key>StandardErrorPath</key><string>{log}</string>
</dict></plist>
""")
        subprocess.run(["launchctl", "load", str(plist)], check=True)
        return print(f"installed {plist}: polls every {a.every} min, log {log}")
    prefs = load_prefs()
    started = datetime.now(timezone.utc)
    flt = JobFilter(role=prefs.get("role", ""), location=prefs.get("location", ""), since=a.since,
                    level=prefs.get("level"), exclude=prefs.get("exclude", ""))
    companies = load_companies()
    matches, errors, stats = run_search(flt, prefs.get("role", ""), companies, keywords=prefs.get("server_keywords"))
    if "max_required_years" in prefs:  # warms data/jd_cache so the search's fit check is instant
        from .fit import apply
        cfgs = {(d["name"], d["source"]): d for d in json.loads(COMPANIES_FILE.read_text())}
        apply(matches, cfgs, prefs["max_required_years"], prefs.get("preferred_years", []))
    POLL_STATE.write_text(json.dumps({"started_at": started.isoformat(),
                                      "finished_at": datetime.now(timezone.utc).isoformat(), "since": a.since,
                                      "new": stats["new_since_last_run"], "errors": errors}, indent=2))
    secs = (datetime.now(timezone.utc) - started).total_seconds()
    print(f"{started:%Y-%m-%d %H:%M} poll: {stats['fetched']} jobs, {stats['new_since_last_run']} new, "
          f"{len(matches)} matches, {len(errors)} failed, {secs:.0f}s")


def cmd_companies(a):
    for c in load_companies(sources=a.source, tags=a.tag):
        print(f"{c.source:16} {c.name:28} {','.join(c.tags):20} {json.dumps(c.config)}")


def cmd_sources(a):
    for name, cls in sorted(REGISTRY.items()):
        print(f"{name:16} keyword-search={'yes' if cls.supports_keyword else 'no '}  url: {cls.url_patterns[0] if cls.url_patterns else '-'}")


def detect(url: str):
    for cls in REGISTRY.values():
        cfg = cls.from_url(url)
        if cfg:
            return cfg
    return None


def cmd_add(a):
    cfg = detect(a.url)
    if not cfg:
        sys.exit(f"could not detect ATS for {a.url}; supported: {', '.join(REGISTRY)}")
    entry = {"name": a.name, **cfg, "tags": a.tags.split(",") if a.tags else []}
    _, jobs, err = fetch_company(Company.from_dict(dict(entry)))
    if err:
        sys.exit(f"detected {cfg} but fetch failed: {err}")
    data = json.loads(COMPANIES_FILE.read_text()) if COMPANIES_FILE.exists() else []
    data = [d for d in data if d["name"].lower() != a.name.lower()] + [entry]
    COMPANIES_FILE.write_text(json.dumps(sorted(data, key=lambda d: (d["source"], d["name"].lower())), indent=2) + "\n")
    print(f"added {a.name}: {cfg} ({len(jobs)} open jobs)")


def cmd_verify(a):
    from concurrent.futures import ThreadPoolExecutor
    companies = load_companies(a.company, a.tag, a.source)
    bad = []
    with ThreadPoolExecutor(16) as ex:
        for c, jobs, err in ex.map(fetch_company, companies):
            print(f"{'FAIL' if err else 'ok  '} {c.source:16} {c.name:28} {err or str(len(jobs)) + ' jobs'}")
            if err:
                bad.append(c.name)
    print(f"\n{len(companies) - len(bad)}/{len(companies)} ok", file=sys.stderr)


def cmd_mark(a):
    from .tracker import build, sync_from_excel
    store = Store(DB_FILE)
    sync_from_excel(store)  # keep any edits made in Excel before overwriting the file
    for uid in a.uid:
        print(f"{uid}: {'ok' if store.set_status(uid, a.status, a.note or '', a.status_url or '', a.action or '') else 'not found'}")
    if a.status in APPLIED_STAGES:  # application done: keep the resume, drop form-filling scratch
        from .cleanup import Cleaner
        c = Cleaner()
        c.after_application(set(a.uid))
        print(c.summary())
    path, n, _ = build(sync=False)
    print(f"tracker updated: {path} ({n} applications)")


def cmd_clean(a):
    from .cleanup import Cleaner
    c = Cleaner(dry_run=a.dry_run)
    c.run(draft_days=a.draft_days)
    print(c.summary())


def cmd_tracker(a):
    from .tracker import build
    path, n, synced = build()
    print(f"{path}: {n} applications" + (f", {synced} edits synced from Excel" if synced else ""))
    if a.open:
        import subprocess
        subprocess.run(["open", str(path)])


def cmd_list(a):
    for j in Store(DB_FILE).by_status(a.status):
        print(f"{j['company'][:18]:18} | {j['title'][:60]:60} | {j['url']} | {j['uid']} {j['notes']}")


def cmd_jd(a):
    from .tailor import fetch_jd
    text, meta = fetch_jd(a.ref)
    print(f"# {meta.get('company')} | {meta.get('title')} | {meta.get('url')}\n\n{text}")


def cmd_tailor(a):
    from .tailor import create, report
    d = create(a.ref)
    print(f"workspace: {d}\n")
    print(report(d))


def cmd_compose(a):
    from pathlib import Path
    from .bank import compose
    from .tailor import create
    if a.jd_file:
        from .tailor import create_custom
        d = create_custom(a.ref or "", Path(a.jd_file).read_text(), a.company, a.title, a.location or "")
    elif not a.ref:
        raise SystemExit("compose needs a job uid, job URL or workspace, or --jd-file with --company and --title")
    elif Path(a.ref).is_dir():
        d = Path(a.ref)
    else:
        d = create(a.ref)
    if "applied" in d.resolve().parts:
        raise SystemExit(f"{d} is a submitted-application archive; compose would overwrite its PDF. Copy it to resume/tailored/_<name> first.")
    print(f"workspace: {d}")
    s = compose(d)
    print(f"ATS {s['score']}/100 | {s['pages']} page | PDF: {s['pdf']}")
    print("bullets: " + ", ".join(f"{j} {i}={'master' if src == 'master' else 'variant'}" for j, i, src, _ in s["picks"]))
    if s["new_skills"]:
        print("skills added that are not on master.json (study these): " + ", ".join(s["new_skills"]))
    if s.get("left_out"):
        print("JD skills left out (nothing on the resume backs them; max 4 unbacked): " + ", ".join(s["left_out"]))
    if s["uncovered_in_bullets"]:
        print("JD skills only in the Skills section (no bullet mentions them): " + ", ".join(s["uncovered_in_bullets"]))
    for line in s["warns"]:
        print("  " + line)
    if s["fails"]:
        print("FAILS (fix by hand in resume.json, then render):")
        for line in s["fails"]:
            print("  " + line)
    else:
        print("all resume rules pass")


def cmd_answer(a):
    from .answers import answer_many
    if a.file:
        items = json.loads(Path(a.file).read_text() if a.file != "-" else sys.stdin.read())
        items = [dict(i, question=i.get("question") or i.get("label", "")) for i in items]  # raw __jh.scan() output
    else:
        items = [{"question": a.question, "options": a.options.split("|") if a.options else None}]
    jd = Path(a.jd).read_text() if getattr(a, "jd", None) else ""
    out = answer_many(items, a.company or "", jd)
    print(json.dumps(out if a.file else out[0], indent=2))
    if any(o["source"] == "ASK" for o in out):
        print("ASK THE USER: " + " | ".join(o["question"] for o in out if o["source"] == "ASK"), file=sys.stderr)


def cmd_applypack(a):
    from .answers import applypack
    p = applypack(Path(a.dir))
    print(f"{Path(a.dir) / 'applypack.json'}: {p['job']['company']} | {p['job']['title']}")
    print(f"resume: {p['resume_pdf']}\naccount: {p['account_rule']}\nexpected CTC: {p['work']['expected_ctc_lpa']} LPA ({p['work']['expected_ctc_why']})")
    for w in p["warnings"]:
        print(f"  WARN {w}")
    for e in p["errors"]:
        print(f"  ERROR {e}")
    print("STOP: fix the errors before opening the browser" if p["errors"] else "pre-browser checks pass")
    if p["errors"]:
        sys.exit(1)


def cmd_bank(a):
    from .bank import build
    build(verbose=True)


def cmd_ats(a):
    from pathlib import Path
    from .tailor import report
    print(report(Path(a.dir)))


def cmd_render(a):
    from pathlib import Path
    from .tailor import render, report
    d = Path(a.dir)
    pdf, pages = render(d)
    print(report(d))
    print(f"\nPDF: {pdf} ({pages} page{'s' if pages != 1 else ''}){'  WARNING: over 1 page' if pages > 1 else ''}")


def cmd_formtext(a):
    from pathlib import Path
    from .formtext import form_fields, format_fields
    from .resume import load
    d = Path(a.dir)
    f = form_fields(load(d / "resume.json" if d.is_dir() else d), a.max_chars, a.bullet)
    text = format_fields(f)
    if d.is_dir():
        (d / "form_fields.txt").write_text(text)
        (d / "form_fields.json").write_text(json.dumps(f, indent=2))
    print(json.dumps(f, indent=2) if a.json else text)


def cmd_linkedin(a):
    from .linkedin import main as linkedin_main
    linkedin_main(a)


def cmd_review(a):
    from .review import run
    print(run())


def cmd_unwrap(a):
    from .formtext import unwrap
    print(unwrap(sys.stdin.read(), sentence_items=a.items))


def cmd_init(a):
    from .setup import init
    init(field=a.field, answers_file=a.answers, resume=a.resume, yes=a.yes)


def cmd_build(a):
    from .setup import build
    build()


def cmd_doctor(a):
    from .setup import doctor
    sys.exit(1 if doctor() else 0)


def cmd_privacy(a):
    from .setup import install_hook, privacy_check
    if a.install_hook:
        install_hook()
        return
    sys.exit(privacy_check(a.files, staged=a.staged))


def cmd_master(a):
    from .setup import render_master
    render_master()


def cmd_lexicon(a):
    from .setup import lexicon
    lexicon(jd_dir=a.jds, top=a.top, accept=a.accept)


def main(argv=None):
    p = argparse.ArgumentParser(prog="jobhunt", description="Find jobs, tailor resumes, apply and track: any field. Start with `init`, then `doctor`.")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("search", help="search all configured companies")
    s.add_argument("-r", "--role", default="", help="comma-separated, e.g. 'backend, sde' (synonyms expanded)")
    s.add_argument("-l", "--location", default="", help="comma-separated, e.g. 'bangalore, remote' or 'india'")
    s.add_argument("-s", "--since", help="max posting age: 6h, 2d, 1w")
    s.add_argument("--level", choices=["intern", "entry", "mid", "senior"], help="drops titles above/below this level")
    s.add_argument("-x", "--exclude", default="", help="comma-separated title words to drop")
    s.add_argument("-c", "--company", action="append", help="limit to company (repeatable)")
    s.add_argument("-t", "--tag", action="append", help="limit to companies with tag (repeatable)")
    s.add_argument("--source", action="append", help="limit to ATS source (repeatable)")
    s.add_argument("--include-undated", action="store_true")
    s.add_argument("--prefs", action="store_true", help="fill any unset role/location/level/exclude from data/preferences.json")
    s.add_argument("--by-date", action="store_true", help="sort purely by recency (ignore location priority)")
    s.add_argument("--no-fit", action="store_true", help="skip the JD years-of-experience check")
    s.add_argument("--live", action="store_true", help="always fetch now, even if the background poll is fresh")
    s.add_argument("--hide-seen", action="store_true", help="hide jobs already marked applied/skipped/etc")
    s.add_argument("-n", "--limit", type=int, default=50)
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_search)

    po = sub.add_parser("poll", help="refresh jobs.db + JD cache for the preference search (run by launchd)")
    po.add_argument("-s", "--since", default="3d", help="window to fetch; cached searches can ask for up to this")
    po.add_argument("--install", action="store_true", help="install the launchd agent")
    po.add_argument("--uninstall", action="store_true", help="remove the launchd agent")
    po.add_argument("--every", type=int, default=30, help="minutes between polls (with --install)")
    po.set_defaults(func=cmd_poll)

    c = sub.add_parser("companies", help="list configured companies")
    c.add_argument("--source", action="append")
    c.add_argument("-t", "--tag", action="append")
    c.set_defaults(func=cmd_companies)

    sub.add_parser("sources", help="list supported ATS adapters").set_defaults(func=cmd_sources)

    ad = sub.add_parser("add", help="add a company from its careers/job URL (auto-detects ATS)")
    ad.add_argument("url")
    ad.add_argument("--name", required=True)
    ad.add_argument("--tags", default="")
    ad.set_defaults(func=cmd_add)

    v = sub.add_parser("verify", help="check every company's feed works")
    v.add_argument("-c", "--company", action="append")
    v.add_argument("-t", "--tag", action="append")
    v.add_argument("--source", action="append")
    v.set_defaults(func=cmd_verify)

    m = sub.add_parser("mark", help="set application status for job uid(s)")
    m.add_argument("status", choices=STATUSES)
    m.add_argument("uid", nargs="+")
    m.add_argument("--note")
    m.add_argument("--status-url", help="link where this application's status can be checked")
    m.add_argument("--action", help="test/assignment the user must do: '<url> | <steps, deadline>' (use with status assessment)")
    m.set_defaults(func=cmd_mark)

    cl = sub.add_parser("clean", help="archive applied resumes to resume/applied/<Company>/<role>/, delete scratch")
    cl.add_argument("--dry-run", action="store_true", help="only list what would be deleted")
    cl.add_argument("--draft-days", type=int, default=14, help="delete unapplied tailored drafts older than this")
    cl.set_defaults(func=cmd_clean)

    tr = sub.add_parser("tracker", help="rebuild Applications.xlsx (applied jobs) from the DB")
    tr.add_argument("--open", action="store_true", help="open it in Excel/Numbers")
    tr.set_defaults(func=cmd_tracker)

    ls = sub.add_parser("list", help="list jobs by status")
    ls.add_argument("status", choices=STATUSES)
    ls.set_defaults(func=cmd_list)

    jd = sub.add_parser("jd", help="print full job description for a job uid or posting URL")
    jd.add_argument("ref")
    jd.set_defaults(func=cmd_jd)

    tl = sub.add_parser("tailor", help="create resume/tailored/<job>/ with JD + master copy, and score it")
    tl.add_argument("ref", help="job uid (from search --json / results/latest.json) or posting URL")
    tl.set_defaults(func=cmd_tailor)

    co = sub.add_parser("compose", help="tailor automatically: pick bank bullets + JD skills, render, check (uid, URL or workspace)")
    co.add_argument("ref", nargs="?", default="", help="job uid, job URL or workspace (with --jd-file: the job URL, optional)")
    co.add_argument("--jd-file", help="custom careers site (no adapter): JD text file; needs --company and --title")
    co.add_argument("--company"); co.add_argument("--title"); co.add_argument("--location")
    co.set_defaults(func=cmd_compose)

    an = sub.add_parser("answer", help="answer form questions from data/answers.json (one, or a JSON list with --file)")
    an.add_argument("question", nargs="?", default="")
    an.add_argument("--options", help="the form's options separated by |")
    an.add_argument("--company")
    an.add_argument("--file", help='JSON [{"question":..,"options":[..]}], or - for stdin')
    an.add_argument("--jd", help="the job description file (workspace jd.txt): years questions get the number it asks for")
    an.set_defaults(func=cmd_answer)

    ap = sub.add_parser("applypack", help="write <workspace>/applypack.json (all form values) and run pre-browser checks")
    ap.add_argument("dir")
    ap.set_defaults(func=cmd_applypack)

    bk = sub.add_parser("bank", help="rebuild data/bullet_bank.json from master + every tailored/applied resume")
    bk.set_defaults(func=cmd_bank)

    at = sub.add_parser("ats", help="re-score a tailored workspace's resume.json against its jd.txt")
    at.add_argument("dir")
    at.set_defaults(func=cmd_ats)

    rd = sub.add_parser("render", help="render a workspace's resume.json to PDF and score it")
    rd.add_argument("dir")
    rd.set_defaults(func=cmd_render)

    ft = sub.add_parser("formtext", help="paste-ready form field text (role descriptions etc.) from a workspace's resume.json")
    ft.add_argument("dir", help="tailored workspace dir or a resume .json")
    ft.add_argument("--max-chars", type=int, help="field limit; drops whole trailing bullets to fit")
    ft.add_argument("--bullet", default="• ", help="bullet prefix (use '- ' if a portal mangles unicode)")
    ft.add_argument("--json", action="store_true")
    ft.set_defaults(func=cmd_formtext)

    li = sub.add_parser("linkedin", help="newest LinkedIn jobs that fit the profile (only when the user asks for the LinkedIn filter)")
    li.add_argument("-k", "--keywords", default="", help="comma-separated searches; OR inside one keeps requests low")
    li.add_argument("--hours", type=float, default=4, help="posted within this many hours (default 4)")
    li.add_argument("--pages", type=int, default=2, help="listing pages of 10 per search (default 2)")
    li.add_argument("-n", "--limit", type=int, default=10, help="how many candidates to list")
    li.add_argument("--budget", type=int, default=25, help="max LinkedIn requests this run (capped at 25)")
    li.add_argument("--check", action="store_true", help="also fetch JDs from outside the account (1 request per job, draws 429s)")
    li.add_argument("-v", "--verbose", action="store_true", help="also list skipped jobs and why")
    li.add_argument("--judge", metavar="JOB_ID", help="verdict for a JD read on the logged-in job page (needs --jd-file)")
    li.add_argument("--jd-file", help="file with the JD text copied from the job page")
    li.add_argument("--title"); li.add_argument("--company"); li.add_argument("--location")
    li.add_argument("--applicants"); li.add_argument("--industry")
    li.set_defaults(func=cmd_linkedin)

    sub.add_parser("review", help="callback review: days since each application, response rates, REVIEW DUE flag").set_defaults(func=cmd_review)

    uw = sub.add_parser("unwrap", help="stdin -> text with hard line wraps removed (bullets/paragraphs kept)")
    uw.add_argument("--items", action="store_true", help="treat each sentence-ending line as a separate item (descriptions)")
    uw.set_defaults(func=cmd_unwrap)

    it = sub.add_parser("init", help="first-time setup wizard: field, profile, preferences, resume, Keychain (never overwrites)")
    it.add_argument("--field", default="", help="field pack in templates/fields/ (software, accounting, generic...)")
    it.add_argument("--answers", default="", help="JSON file with the wizard answers (non-interactive; see docs/SETUP.md)")
    it.add_argument("--resume", default="", help="path to your resume PDF")
    it.add_argument("--yes", action="store_true", help="accept defaults, no prompts")
    it.set_defaults(func=cmd_init)
    sub.add_parser("build", help="regenerate data/me.json + generated browser scripts from data/answers.json and resume/master.json").set_defaults(func=cmd_build)
    sub.add_parser("master", help="render resume/master.json to resume/master/ and score it against data/global_jd.txt").set_defaults(func=cmd_master)
    sub.add_parser("doctor", help="check the setup and list what is missing").set_defaults(func=cmd_doctor)
    pc = sub.add_parser("privacy-check", help="fail if tracked/staged files contain personal data (used by the git pre-commit hook)")
    pc.add_argument("files", nargs="*"); pc.add_argument("--staged", action="store_true"); pc.add_argument("--install-hook", action="store_true")
    pc.set_defaults(func=cmd_privacy)
    lx = sub.add_parser("lexicon", help="build the ATS keyword list for a new field from real JDs")
    lx.add_argument("--jds", default="", help="folder of .txt JDs (default: data/jd_cache + resume JDs)")
    lx.add_argument("--top", type=int, default=120); lx.add_argument("--accept", default="", help="merge a pruned candidates file")
    lx.set_defaults(func=cmd_lexicon)

    a = p.parse_args(argv)
    a.func(a)
