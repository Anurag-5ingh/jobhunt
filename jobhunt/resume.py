"""Render a resume JSON (see resume/master.json) to an ATS-friendly single-column HTML/PDF.

Layout (user, 2026-12-04, modelled on a teammate's resume): plain Charter 10.5pt, no italics, bold "Title, Company"
line per job, left-aligned bullets with up to 2 bold showcase terms each, "Software Engineer" headline, icon contact row. Vertical spacing is stretched to fill the page
(see layout()), which never changes where lines wrap.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from html import escape
from pathlib import Path

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome", "chromium",
]

PAGE_W_MM, PAGE_H_MM = 210, 297
MARGIN_V_IN, MARGIN_H_IN = 0.38, 0.34

# --lh (line height) and --g (gap multiplier) are tuned by layout() to fill the page; they don't affect wrapping.
CSS = f"""
@page {{ size: A4; margin: {MARGIN_V_IN}in {MARGIN_H_IN}in; }}
@media screen {{ body {{ width: calc({PAGE_W_MM}mm - {2 * MARGIN_H_IN}in); }} }}
:root {{ --lh: 1.2; --g: 1; }}
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ font-family: Charter, "Bitstream Charter", Georgia, serif; font-size: 10pt; line-height: var(--lh); color: #000; }}
a {{ color: #000; text-decoration: none; }}
h1 {{ font-size: 21pt; font-weight: bold; text-align: center; line-height: 1.1; }}
.headline {{ text-align: center; font-size: 11.5pt; font-weight: bold; margin-top: calc(var(--g) * 3px); }}
.contact {{ text-align: center; font-size: 10pt; margin-top: calc(var(--g) * 3px); }}
.contact span {{ margin: 0 7px; white-space: nowrap; }}
.contact svg, .ext svg {{ width: 0.85em; height: 0.85em; vertical-align: -0.08em; margin-right: 3px; }}
h2 {{ font-size: 12.5pt; font-weight: bold; border-bottom: 1px solid #000; line-height: 1.15;
      margin: calc(var(--g) * 9px) 0 calc(var(--g) * 5px); padding-bottom: 1px; }}
.row {{ display: flex; justify-content: space-between; align-items: baseline; }}
.org {{ font-weight: bold; font-size: 10.5pt; }}
.date {{ font-size: 10pt; }}
.role {{ font-style: normal; }}
.entry + .entry {{ margin-top: calc(var(--g) * 8px); }}
ul {{ margin: calc(var(--g) * 3px) 0 0 7px; padding-left: 0; list-style: none; }}
li {{ text-align: left; margin-bottom: calc(var(--g) * 3.5px); padding-left: 11px; text-indent: -11px; }}
li > .bul {{ display: inline-block; width: 11px; text-indent: 0; }}
li:last-child {{ margin-bottom: 0; }}
.proj ul {{ margin-left: 7px; }}
.skills li {{ text-align: left; }}
.degree {{ font-size: 10pt; }}
li b {{ font-weight: bold; }}
.ext svg {{ width: 0.75em; height: 0.75em; vertical-align: 0.35em; margin-left: 4px; }}
"""

_SVG = '<svg viewBox="0 0 16 16" aria-hidden="true">{}</svg>'
ICONS = {
    "email": '<path d="M1 3h14v10H1z" fill="#000"/><path d="M1 3l7 5 7-5" stroke="#fff" fill="none" stroke-width="1.3"/>',
    "phone": '<path d="M3 1l3 0 1.5 4-2 1.5c1 2 2 3 4 4l1.5-2 4 1.5v3c0 1-1 2-2 2C7 15 1 9 1 3c0-1 1-2 2-2z" fill="#000"/>',
    "linkedin": '<rect x="1" y="1" width="14" height="14" rx="2" fill="#000"/><path d="M4 6.5h2V12H4zM5 3.6a1.1 1.1 0 1 1 0 2.2 1.1 1.1 0 0 1 0-2.2zM7.5 6.5h1.9v.8c.4-.6 1-1 2-1 1.6 0 2.1 1 2.1 2.6V12h-2V9.3c0-.7-.2-1.2-.9-1.2s-1.1.5-1.1 1.2V12h-2z" fill="#fff"/>',
    "github": '<path fill="#000" d="M8 0a8 8 0 0 0-2.5 15.6c.4 0 .5-.2.5-.4v-1.5c-2.2.5-2.7-1-2.7-1-.4-.9-.9-1.2-.9-1.2-.7-.5.1-.5.1-.5.8.1 1.2.8 1.2.8.7 1.3 1.9.9 2.3.7.1-.5.3-.9.5-1.1-1.8-.2-3.6-.9-3.6-4 0-.9.3-1.6.8-2.1-.1-.2-.4-1 .1-2.1 0 0 .7-.2 2.2.8a7.5 7.5 0 0 1 4 0c1.5-1 2.2-.8 2.2-.8.4 1.1.2 1.9.1 2.1.5.6.8 1.3.8 2.1 0 3.1-1.9 3.8-3.6 4 .3.3.6.8.6 1.5v2.2c0 .2.1.5.6.4A8 8 0 0 0 8 0z"/>',
    "code": '<circle cx="8" cy="8" r="7.5" fill="#000"/><path d="M6 5L3.5 8 6 11M10 5l2.5 3-2.5 3M9 4.5l-2 7" stroke="#fff" fill="none" stroke-width="1.2"/>',
    "ext": '<path d="M9 1h6v6M15 1L7 9M12 10v5H1V4h5" stroke="#000" fill="none" stroke-width="1.5"/>',
}


def _icon(name: str) -> str:
    return _SVG.format(ICONS[name])


def _link_icon(label: str, url: str) -> str:
    s = (label + url).lower()
    return "linkedin" if "linkedin" in s else "github" if "github" in s else "code"


def link_text(link: dict) -> str:
    """What the contact row shows: the link's label with the URL behind it, exactly like the original resume
    (user, 2026-11-21: the header is static). A link's own "text" overrides the label."""
    return link.get("text") or link["label"]


def load(path) -> dict:
    return json.loads(Path(path).read_text())


def _bold(text: str, terms) -> str:
    """Escape text and bold up to MAX_BOLD showcase terms (whole words, first match of each, priority order).
    Bold is styling only: the PDF text layer the ATS reads is unchanged."""
    out = escape(text)
    spans = []
    for t in terms:
        m = re.search(r"(?<![\w.+#/-])" + re.escape(escape(t)) + r"(?![\w+#-])", out)
        if m and not any(m.start() < e and s0 < m.end() for s0, e in spans):
            spans.append((m.start(), m.end()))
        if len(spans) >= MAX_BOLD:
            break
    # user 2026-12-04: also bold every statistic (30+, 50K+, 40%, 99.5%, 1,200+, 10M+, under 2 seconds)
    for m in re.finditer(r"(?<![\w.])\d[\d,.]*(?:[KM]\+?|\+|%)(?![\w])|(?<![\w.])\d+ seconds\b", out):
        if not any(m.start() < e and s0 < m.end() for s0, e in spans):
            spans.append((m.start(), m.end()))
    for s0, e in sorted(spans, reverse=True):
        out = out[:s0] + "<b>" + out[s0:e] + "</b>" + out[e:]
    return out


MAX_BOLD = 2


def _ul(items, cls="", terms=None) -> str:
    # a real "•" character, not a CSS list marker: Chrome draws markers as shapes, so the PDF text layer had no bullets
    # and ATS parsers saw each job as one paragraph (callback review 2026-12-02; the user's original PDF has "•")
    return f'<ul class="{cls}">' + "".join(f'<li><span class="bul">•</span>{_bold(b, terms)}</li>' for b in items if b) + "</ul>"


def _dates(e) -> str:
    return escape(" – ".join(x for x in (e.get("start"), e.get("end")) if x))


def to_html(r: dict, lh: float = 1.2, gap: float = 1.0, measure: bool = False) -> str:
    c = r.get("contact", {})
    contact = []
    if c.get("email"):
        contact.append(f'<a href="mailto:{escape(c["email"])}">{_icon("email")}{escape(c["email"])}</a>')
    if c.get("phone"):
        contact.append(f'{_icon("phone")}{escape(c["phone"])}')
    contact += [f'<a href="{escape(l["url"])}">{_icon(_link_icon(l["label"], l["url"]))}{escape(link_text(l))}</a>'
                for l in c.get("links", [])]
    out = [f"<h1>{escape(r['name'].upper())}</h1>"]
    if r.get("headline"):  # optional one-line title under the name (preview 2026-11-27)
        out.append(f'<div class="headline">{escape(r["headline"])}</div>')
    out += ['<div class="contact">' + "".join(f"<span>{x}</span>" for x in contact) + "</div>"]

    bold = r.get("bold_terms") or []
    if r.get("experience"):
        out.append("<h2>Experience</h2>")
        for e in r["experience"]:
            # user 2026-12-04: company (bold) + dates on line 1, title (plain, not italic) + location on line 2
            out.append(f'<div class="entry exp" data-entry="{escape(e["company"])}"><div class="row"><span class="org">{escape(e["company"])}</span>'
                       f'<span class="date">{_dates(e)}</span></div>'
                       f'<div class="row"><span class="role">{escape(e["title"])}</span>'
                       f'<span class="role">{escape(e.get("location", ""))}</span></div>{_ul(e.get("bullets", []), terms=bold)}</div>')
    if r.get("projects"):
        out.append("<h2>Projects</h2>")
        for p in r["projects"]:
            name = escape(p["name"])
            if p.get("url"):
                name = f'<a href="{escape(p["url"])}">{name}<span class="ext">{_icon("ext")}</span></a>'
            tech = f' <span class="role">| {escape(p["tech"])}</span>' if p.get("tech") else ""
            out.append(f'<div class="entry proj" data-entry="{escape(p["name"])}"><div class="row"><span class="org">{name}{tech}</span>'
                       f'<span class="date">{_dates(p)}</span></div>{_ul(p.get("bullets", []), terms=bold)}</div>')
    if r.get("skills"):
        out.append("<h2>Skills</h2>")
        out.append('<ul class="skills">' + "".join(
            f"<li><span class=\"bul\">•</span><b>{escape(s['category'])}:</b> {escape(', '.join(s['items']))}</li>" for s in r["skills"]) + "</ul>")
    if r.get("education"):
        out.append("<h2>Education</h2>")
        for e in r["education"]:
            out.append(f'<div class="entry"><div class="row"><span class="org">{escape(e["school"])}</span>'
                       f'<span class="date">{_dates(e)}</span></div><div class="row"><span class="degree">{escape(e.get("degree", ""))}</span>'
                       f'<span class="role">{escape(e.get("location", ""))}</span></div></div>')
    if r.get("certifications"):
        out.append("<h2>Certifications</h2>" + _ul(r["certifications"]))
    if r.get("achievements"):
        out.append("<h2>Achievements</h2>" + _ul(r["achievements"], terms=bold))
    title = escape(f"{r['name']} Resume")
    script = f"<script>{MEASURE_JS}</script>" if measure else ""
    return (f'<!doctype html><html><head><meta charset="utf-8"><title>{title}</title><style>{CSS}</style>'
            f'<style>:root {{ --lh: {lh}; --g: {gap}; }}</style></head><body>{"".join(out)}{script}</body></html>')


# Runs inside headless Chrome: counts rendered lines per bullet and finds the spacing that fills the page.
MEASURE_JS = """
(function () {
  var avail = (%(h)s * 96 / 25.4) - 2 * %(mv)s * 96;
  var root = document.documentElement.style;
  function set(t) { root.setProperty('--lh', (1.12 + 0.26 * t).toFixed(3)); root.setProperty('--g', (1 + 1.6 * t).toFixed(3)); }
  function height() { return document.body.getBoundingClientRect().height; }
  var lo = 0, hi = 1;
  set(0);
  var h0 = height();
  if (h0 <= avail * 0.99) {
    set(1);
    if (height() <= avail * 0.99) lo = 1;
    else for (var i = 0; i < 18; i++) { var m = (lo + hi) / 2; set(m); if (height() <= avail * 0.99) lo = m; else hi = m; }
  }
  set(lo);
  var bullets = [];
  function measure(li, sec, entry) {
    var range = document.createRange(); range.selectNodeContents(li);
    var rects = Array.from(range.getClientRects()).filter(function (r) { return r.width > 0; });
    // group boxes into visual lines: bold spans sit a pixel or two off the regular text's top (2026-12-04)
    var half = parseFloat(getComputedStyle(li).fontSize) * 0.6, tops = {};
    rects.sort(function (a, b) { return a.top - b.top; }).forEach(function (r) {
      var k = Object.keys(tops).map(Number).find(function (t) { return Math.abs(t - r.top) < half; });
      if (k === undefined) k = r.top; tops[k] = Math.max(tops[k] || 0, r.right); });
    var keys = Object.keys(tops).map(Number).sort(function (a, b) { return a - b; });
    var box = li.getBoundingClientRect();
    bullets.push({section: sec, entry: entry, lines: keys.length,
                  last_line: keys.length ? (tops[keys[keys.length - 1]] - box.left) / box.width : 0,
                  text: li.textContent.slice(0, 60)});
  }
  document.querySelectorAll('.entry li').forEach(function (li) {
    var sec = li.closest('.exp') ? 'experience' : li.closest('.proj') ? 'project' : 'other';
    var en = li.closest('.entry'); var entry = en.getAttribute('data-entry') || en.querySelector('.org').textContent.trim();
    measure(li, sec, entry);
  });
  // user 2026-12-04: every Skills line keeps its line count (1) when tailored
  document.querySelectorAll('ul.skills li').forEach(function (li) {
    var b = li.querySelector('b'); measure(li, 'skills', b ? b.textContent.replace(/:\s*$/, '').trim() : '');
  });
  var pre = document.createElement('pre'); pre.id = 'measure';
  pre.textContent = JSON.stringify({t: lo, lh: 1.12 + 0.26 * lo, gap: 1 + 1.6 * lo,
                                    natural_fill: h0 / avail, fill: height() / avail, bullets: bullets});
  document.body.appendChild(pre);
})();
""" % {"h": PAGE_H_MM, "mv": MARGIN_V_IN}


def to_text(r: dict) -> str:
    """Plain text of everything an ATS would parse; used for keyword scoring."""
    parts = [r.get("name", ""), r.get("headline", "")]
    for e in r.get("experience", []):
        parts += [e.get("company", ""), e.get("title", "")] + e.get("bullets", [])
    for p in r.get("projects", []):
        parts += [p.get("name", ""), p.get("tech", "")] + p.get("bullets", [])
    for s in r.get("skills", []):
        parts.append(f"{s['category']}: {', '.join(s['items'])}")
    for e in r.get("education", []):
        parts += [e.get("school", ""), e.get("degree", "")]
    parts += r.get("certifications", []) + r.get("achievements", [])
    return "\n".join(p for p in parts if p)


def _chrome() -> str:
    for c in CHROME_CANDIDATES:
        if Path(c).exists() or shutil.which(c):
            return c
    raise RuntimeError("Chrome/Chromium not found; needed to print PDF")


def layout(r: dict) -> dict:
    """Measure the rendered resume: {lh, gap, fill, natural_fill, bullets: [{section, entry, lines, last_line}]}.
    fill/natural_fill = page height used with/without stretched spacing (1.0 = full page)."""
    with tempfile.TemporaryDirectory() as td:
        html = Path(td) / "resume.html"
        html.write_text(to_html(r, measure=True))
        out = subprocess.run([_chrome(), "--headless=new", "--disable-gpu", f"--user-data-dir={td}/profile",
                              "--window-size=1200,2000", "--dump-dom", html.as_uri()],
                             check=True, capture_output=True, text=True, timeout=90).stdout
    m = re.search(r'<pre id="measure">(.*?)</pre>', out, re.S)
    if not m:
        raise RuntimeError("layout measurement failed")
    return json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))


def _print(r: dict, out_pdf: Path, lh: float, gap: float) -> int:
    with tempfile.TemporaryDirectory() as td:
        html = Path(td) / "resume.html"
        html.write_text(to_html(r, lh, gap))
        subprocess.run([_chrome(), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        f"--user-data-dir={td}/profile", f"--print-to-pdf={out_pdf}", html.as_uri()],
                       check=True, capture_output=True, timeout=90)
    return len(re.findall(rb"/Type\s*/Page[^s]", out_pdf.read_bytes()))


def to_pdf(r: dict, out_pdf: Path, lay: dict = None) -> int:
    """Write the PDF with page-filling spacing and return its page count."""
    out_pdf = Path(out_pdf).resolve()
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    lay = lay or layout(r)
    lh, gap = lay["lh"], lay["gap"]
    pages = _print(r, out_pdf, lh, gap)
    while pages > 1 and lh > 1.12:  # print layout can differ by a pixel or two from screen measurement
        lh, gap = max(1.12, lh - 0.02), max(1.0, gap - 0.1)
        pages = _print(r, out_pdf, lh, gap)
    return pages
