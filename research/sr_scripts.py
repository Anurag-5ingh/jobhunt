"""Write .browser-output/scripts/sr_fill.js (SmartRecruiters city, experience, education) for a workspace.

usage: python3 research/sr_scripts.py resume/tailored/<ws>
Then run it with browser_run_code_unsafe(filename=".browser-output/scripts/sr_fill.js").
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def month(ym):  # "2019-08" -> "Aug 2019"
    y, m = ym.split("-")
    return f"{MONTHS[int(m) - 1]} {y}"


def main(ws):
    ws = (ROOT / ws).resolve() if not Path(ws).is_absolute() else Path(ws)
    f = json.loads((ws / "form_fields.json").read_text())
    ed = json.loads((ROOT / "data" / "answers.json").read_text())["education"]
    import sys; sys.path.insert(0, str(ROOT)); from jobhunt.profile import me; ME = me()
    data = {
        "city": {"search": ME["city"], "option": ", ".join(x for x in (ME["city"], ME["state"], ME["country"]) if x)},
        "experience": [{k: e[k] for k in ("title", "company", "location", "start", "end", "description")}
                       for e in f["experience"]],
        "education": [{
            "school": ed["school"], "school_search": ed["school"],
            "major": ed["major"], "degree": "Bachelor of Technology (B.Tech)",
            "start": month(ed["start"]), "end": month(ed["end"]),
        }],
    }
    js = (ROOT / "jobhunt" / "browser" / "smartrecruiters_fill.js").read_text().replace("__DATA__", json.dumps(data))
    out = ROOT / ".browser-output" / "scripts"
    out.mkdir(parents=True, exist_ok=True)
    (out / "sr_fill.js").write_text(js)
    print(out / "sr_fill.js")


if __name__ == "__main__":
    main(sys.argv[1])
