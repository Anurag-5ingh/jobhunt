"""Naukri search URLs + filters for research/nk_scan.js, built from data/preferences.json (any field).

  python3 research/nk_scan_urls.py [--age 1] [--cities 2] [--roles 4]
prints one JSON object for pw.js:  node research/pw.js research/nk_scan.js --goto https://www.naukri.com \
    --var "__nk=$(python3 research/nk_scan_urls.py)" --max 0
then list never-seen jobs:  python3 research/jh_new.py /tmp/jh/nk_scan.out

Uses preferences: naukri_keywords (else the first roles in "role"), location_priority (top tiers), max_required_years,
exclude (title words), naukri_skip_companies (regex of staffing/low-pay companies).
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
P = json.loads((ROOT / "data" / "preferences.json").read_text())
arg = lambda k, d: int(sys.argv[sys.argv.index(k) + 1]) if k in sys.argv else d
age, n_cities, n_roles = arg("--age", 1), arg("--cities", 3), arg("--roles", 4)

roles = P.get("naukri_keywords") or [r.strip() for r in P.get("role", "").split(",") if r.strip()]
cities = [t[0] for t in P.get("location_priority", []) if t and t[0] != "remote"][:n_cities] or [""]
years = P.get("max_required_years", 3)
slug = lambda s: re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
urls = []
for c in cities:
    for r in roles[:n_roles]:
        path = f"{slug(r)}-jobs" + (f"-in-{slug(c)}" if c else "")
        q = f"k={r.replace(' ', '%20')}" + (f"&l={c.replace(' ', '%20')}" if c else "")
        urls.append(f"https://www.naukri.com/{path}?{q}&experience={years}&jobAge={age}")
excl = [x.strip() for x in P.get("exclude", "").split(",") if x.strip()]
print(json.dumps({"urls": urls, "maxYears": years,
                  "skipCompanies": P.get("naukri_skip_companies", r"staffing|recruit|placement|manpower|consultants\b"),
                  "skipTitles": "|".join(re.escape(x) for x in excl) or "(?!x)x"}))
