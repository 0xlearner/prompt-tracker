"""Pull "People also ask" and "People also search for" out of saved Google results pages.

    python3 -m prompt_tracker.serp        # data/raw/*/google_serp*/ -> data/raw/<phase>/google_related/
"""
import json
import re
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LINK = re.compile(r"^\[(.+?)\]\(https?://[^)]*\)$")


def section(md, title):
    """Non-empty lines from a title line to the next heading."""
    lines = [x.strip() for x in md.splitlines()]
    if title not in lines:
        return []
    out = []
    for line in lines[lines.index(title) + 1:]:
        if line.startswith("#"):
            break
        if line:
            out.append(line)
    return out


def related(md):
    asks = [x for x in section(md, "People also ask") if x.endswith("?") and len(x) < 200 and not LINK.match(x)]
    searches = [m.group(1) for m in map(LINK.match, section(md, "People also search for")) if m]
    return [("also_ask", x) for x in asks] + [("also_search", x) for x in searches]


def main():
    for phase in (ROOT / "data" / "raw").iterdir():
        out, pages, hit = [], 0, 0
        for f in sorted(phase.glob("google_serp*/*.jsonl")):
            for line in f.open():
                r = json.loads(line)
                p = json.loads(r["payload"])
                if (p.get("block") or {}).get("status") != "clean":
                    continue
                pages += 1
                query = urllib.parse.parse_qs(urllib.parse.urlparse(p["input_url"]).query)["q"][0]
                found = related(p.get("content") or "")
                hit += bool(found)
                out += [json.dumps({**r, "source": "google_related",
                                    "payload": json.dumps({"kind": k, "text": t, "query": query})}) for k, t in found]
        if out:
            path = phase / "google_related" / "related.jsonl"
            path.parent.mkdir(exist_ok=True)
            path.write_text("\n".join(out) + "\n")
            print(f"{phase.name}: {pages} clean pages, {hit} with related searches, {len(out)} phrases")


if __name__ == "__main__":
    main()
