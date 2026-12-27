"""Read a PDF the way an ATS parser does: plain extracted text, page count and link URLs.

Uses macOS PDFKit through JXA (osascript), so it needs no pip packages.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

_JXA = """
ObjC.import("PDFKit");
function run(argv) {
  var d = $.PDFDocument.alloc.initWithURL($.NSURL.fileURLWithPath(argv[0]));
  if (!d || d.isNil()) return JSON.stringify({error: "cannot open PDF"});
  var links = [];
  for (var i = 0; i < d.pageCount; i++) {
    var anns = d.pageAtIndex(i).annotations;
    for (var j = 0; j < anns.count; j++) {
      var u = anns.objectAtIndex(j).URL;
      if (u && !u.isNil()) links.push(u.absoluteString.js);
    }
  }
  return JSON.stringify({pages: Number(d.pageCount), text: d.string.js || "", links: links});
}
"""


def extract(pdf) -> dict:
    """{pages, text, links} for a PDF file."""
    out = subprocess.run(["osascript", "-l", "JavaScript", "-e", _JXA, str(Path(pdf).resolve())],
                         capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise RuntimeError(f"PDF text extraction failed: {out.stderr.strip()}")
    data = json.loads(out.stdout)
    if "error" in data:
        raise RuntimeError(data["error"])
    return data
