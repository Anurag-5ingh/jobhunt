"""Keep the workspace small: archive what's worth keeping after an application, delete the rest.

Kept forever (resume/applied/<Company>/<role>/): the submitted PDF, resume.json, jd.txt (postings vanish;
useful for interview prep), job.json (+ applied date and status link) and report.txt (skills added -> study list).
Deleted: form-filling scratch (form_fields.*, report.json, rules.txt), browser snapshots/logs, abandoned drafts,
stale JD cache, old search results, browser caches (logins/cookies are kept) and old never-acted-on DB rows.
"""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from .search import DB_FILE, RESULTS_DIR, ROOT
from .store import APPLIED_STAGES, Store

TAILORED_DIR = ROOT / "resume" / "tailored"
APPLIED_DIR = ROOT / "resume" / "applied"
BROWSER_OUTPUT = ROOT / ".browser-output"
BROWSER_PROFILE = ROOT / ".browser-profile"
JD_CACHE = ROOT / "data" / "jd_cache"
KEEP = {"resume.json", "jd.txt", "job.json", "report.txt"}  # plus the PDF
DRAFT_DAYS, JD_CACHE_DAYS, DB_DAYS = 14, 14, 7  # DB: never-acted-on rows unseen for a week (closed postings)
PROFILE_CACHES = ["Default/Cache", "Default/Code Cache", "Default/GPUCache", "Default/Service Worker/CacheStorage",
                  "Default/Service Worker/ScriptCache", "GrShaderCache", "ShaderCache", "component_crx_cache"]


def _size(p: Path) -> int:
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.exists() else 0


def _age_days(p: Path) -> float:
    return (time.time() - p.stat().st_mtime) / 86400


def _slug(s: str) -> str:
    from .tailor import slug
    return slug(s)


class Cleaner:
    def __init__(self, dry_run: bool = False):
        self.dry_run, self.actions, self.freed = dry_run, [], 0

    def _rm(self, p: Path, why: str):
        if not p.exists():
            return
        self.freed += _size(p)
        self.actions.append(f"delete {p.relative_to(ROOT)}  ({why})")
        if not self.dry_run:
            shutil.rmtree(p) if p.is_dir() else p.unlink()

    def archive(self, ws: Path, job: dict, store: Store = None) -> Path:
        """Move a workspace to resume/applied/<Company>/<role>/ keeping only the files worth keeping."""
        dest = APPLIED_DIR / job["company"].replace("/", "-") / _slug(job.get("title") or ws.name)
        for f in ws.iterdir():
            if f.name not in KEEP and f.suffix != ".pdf":
                self._rm(f, "only needed while filling the form")
        self.actions.append(f"archive {ws.relative_to(ROOT)} -> {dest.relative_to(ROOT)}")
        if self.dry_run:
            return dest
        if store and job.get("uid"):
            row = store.db.execute("SELECT applied_at, status_url, status FROM jobs WHERE uid=?", (job["uid"],)).fetchone()
            if row:
                job.update(applied_at=row[0], status_url=row[1], status=row[2])
                (ws / "job.json").write_text(json.dumps(job, indent=2))
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists() and _uid_of(dest) not in (None, job.get("uid")):
            # another application with the same company+title (other location/team): never overwrite it (PayU 2026-11-25)
            ext = _slug(str(job.get("uid", "")).split(":")[-1]) or "2"
            dest = dest.with_name(dest.name + "-" + ext)
        if dest.exists():
            shutil.rmtree(dest)
        shutil.move(str(ws), str(dest))
        return dest

    def after_application(self, uids) -> None:
        """Run right after `mark applied`: archive the job's workspace and drop browser scratch."""
        store = Store(DB_FILE)
        for ws, job in _workspaces():
            if job.get("uid") in uids:
                self.archive(ws, job, store)
        self.browser_output()

    def browser_output(self):
        files = list(BROWSER_OUTPUT.iterdir()) if BROWSER_OUTPUT.exists() else []
        if not files:
            return
        self.freed += sum(_size(f) for f in files)
        self.actions.append(f"delete {len(files)} browser snapshots/logs in .browser-output (form-filling scratch)")
        if not self.dry_run:
            for f in files:
                shutil.rmtree(f) if f.is_dir() else f.unlink()

    def run(self, draft_days: int = DRAFT_DAYS) -> None:
        store = Store(DB_FILE)
        self.browser_output()
        for ws, job in _workspaces():
            status = store.status_of(job["uid"]) if job.get("uid") else None
            if status in APPLIED_STAGES:
                self.archive(ws, job, store)
            elif status == "skipped" or _age_days(ws / "job.json") >= draft_days:
                self._rm(ws, f"draft never applied ({status or 'unknown'})")
        for f in (JD_CACHE.glob("*.txt") if JD_CACHE.exists() else []):
            if _age_days(f) >= JD_CACHE_DAYS:
                self._rm(f, f"JD cache older than {JD_CACHE_DAYS}d")
        if RESULTS_DIR.exists():
            for f in RESULTS_DIR.glob("*.json"):  # only latest.json / linkedin_latest.json are used (Found Jobs tab)
                if f.name not in ("latest.json", "linkedin_latest.json"):
                    self._rm(f, "old search result")
        if BROWSER_PROFILE.exists() and not (BROWSER_PROFILE / "SingletonLock").exists():
            for c in PROFILE_CACHES:
                self._rm(BROWSER_PROFILE / c, "browser cache (logins kept)")
        elif BROWSER_PROFILE.exists():
            self.actions.append("skip browser cache (browser is open)")
        for d in (ROOT / "jobhunt").rglob("__pycache__"):
            self._rm(d, "python bytecode")
        self.prune_db(store)

    def prune_db(self, store: Store):
        cutoff = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() - DB_DAYS * 86400))
        n = store.db.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('new','skipped') AND last_seen < ?",
                             (cutoff,)).fetchone()[0]
        if not n:
            return
        self.actions.append(f"delete {n} job rows not seen for {DB_DAYS}d and never acted on")
        if not self.dry_run:
            before = _size(DB_FILE)
            store.db.execute("DELETE FROM jobs WHERE status IN ('new','skipped') AND last_seen < ?", (cutoff,))
            store.db.commit()
            store.db.execute("VACUUM")
            self.freed += max(0, before - _size(DB_FILE))

    def summary(self) -> str:
        verb = "would free" if self.dry_run else "freed"
        return "\n".join(self.actions + [f"{len(self.actions)} actions, {verb} {self.freed / 1e6:.1f} MB"])


def _workspaces():
    if not TAILORED_DIR.exists():
        return []
    out = []
    for ws in sorted(TAILORED_DIR.iterdir()):
        if (ws / "job.json").exists():
            out.append((ws, json.loads((ws / "job.json").read_text())))
    return out


def resume_pdf(job: dict):
    """Archived PDF for a job, if any (used by the tracker)."""
    base = APPLIED_DIR / job["company"].replace("/", "-")
    d = base / _slug(job.get("title", ""))
    if job.get("uid") and base.exists():  # same-title applications live in <role>-<job id>/
        d = next((x for x in sorted(base.glob(d.name + "*")) if _uid_of(x) == job["uid"]), d)
    pdfs = sorted(d.glob("*.pdf")) if d.exists() else []
    return pdfs[0] if pdfs else None


def _uid_of(d: Path):
    """uid recorded in an archived workspace's job.json (None when there is none)."""
    try:
        return json.loads((d / "job.json").read_text()).get("uid")
    except (OSError, ValueError):
        return None
