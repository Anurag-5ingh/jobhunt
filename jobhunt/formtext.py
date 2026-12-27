"""Clean text for application-form fields, built from a resume JSON (never from the PDF).

Portals that "autofill from resume" parse the PDF and keep its visual line wraps, so one bullet ends up
split across several lines. These helpers rebuild each field from the structured bullets instead:
one bullet per line, a new line only where a new bullet starts.
"""
from __future__ import annotations

import re
from typing import List, Optional

BULLET = "• "


_ITEM = re.compile(r"^\s*(?:[•\-*–·▪●◦]|\d{1,2}[.)])\s+")


def unwrap(text: str, sentence_items: bool = False) -> str:
    """Undo hard line wraps in ANY pasted/extracted text while keeping real structure.

    - a blank line = paragraph break (kept as one blank line)
    - a line starting with a bullet/number marker = new item on its own line
    - any other line break = a wrap inside a sentence -> joined with a space
    - sentence_items=True (role descriptions, where autofill stripped the bullet symbols): a line that
      ends a sentence followed by one starting with a capital letter also starts a new item
    """
    out: List[str] = []
    for raw in (text or "").replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line:
            if out and out[-1] != "":
                out.append("")
            continue
        new_item = sentence_items and out and re.search(r"[.!?]$", out[-1]) and re.match(r"[A-Z]", line)
        if not out or out[-1] == "" or _ITEM.match(line) or new_item:
            out.append(re.sub(r"\s+", " ", line))
        else:
            out[-1] = out[-1] + " " + re.sub(r"\s+", " ", line)
    while out and out[-1] == "":
        out.pop()
    return "\n".join(out)


def clean(s: str) -> str:
    """Collapse any whitespace/newlines inside a sentence into single spaces."""
    return re.sub(r"\s+", " ", s or "").strip()


def bullets_text(bullets: List[str], max_chars: Optional[int] = None, bullet: str = BULLET) -> str:
    """Join bullets one per line. With max_chars, drop whole trailing bullets (never cut mid-sentence)."""
    lines = [bullet + clean(b) for b in bullets if clean(b)]
    if max_chars:
        while lines and len("\n".join(lines)) > max_chars:
            lines.pop()
    return "\n".join(lines)


def form_fields(resume: dict, max_chars: Optional[int] = None, bullet: str = BULLET) -> dict:
    """Everything a form usually asks for, as paste-ready strings."""
    jobs = [{
        "company": e["company"], "title": e["title"], "location": e.get("location", ""),
        "start": e.get("start", ""), "end": e.get("end", ""),
        "description": bullets_text(e.get("bullets", []), max_chars, bullet),
    } for e in resume.get("experience", [])]
    projects = [{
        "name": p["name"], "url": p.get("url", ""), "tech": p.get("tech", ""),
        "description": bullets_text(p.get("bullets", []), max_chars, bullet),
    } for p in resume.get("projects", [])]
    skills = ", ".join(i for s in resume.get("skills", []) for i in s["items"])
    return {
        "summary": clean(resume.get("summary", "")),
        "experience": jobs,
        "projects": projects,
        "skills_csv": skills,
        "skills_by_category": "\n".join(f"{s['category']}: {', '.join(s['items'])}" for s in resume.get("skills", [])),
        "achievements": bullets_text(resume.get("achievements", []), max_chars, bullet),
    }


def format_fields(f: dict) -> str:
    out = []
    if f["summary"]:
        out += ["## Summary", f["summary"], ""]
    for j in f["experience"]:
        out += [f"## {j['title']} @ {j['company']} ({j['start']} – {j['end']})", j["description"], ""]
    for p in f["projects"]:
        out += [f"## Project: {p['name']}" + (f" ({p['tech']})" if p["tech"] else ""), p["description"], ""]
    out += ["## Skills", f["skills_by_category"], ""]
    if f["achievements"]:
        out += ["## Achievements", f["achievements"]]
    return "\n".join(out).rstrip() + "\n"
