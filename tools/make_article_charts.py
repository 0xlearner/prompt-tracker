"""Draw the blog article's charts from docs/data.json in the nextgensda.com chart style.

    python3 tools/make_article_charts.py <blog folder> <output folder>
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

from build_reports import DATA, REAL, THEMES, pct

blog, out = (Path(p).resolve() for p in sys.argv[1:3])
d = json.loads(DATA.read_text())
fonts = blog / "node_modules/@fontsource-variable"
CSS = f"""@font-face{{font-family:SG;src:url(file://{fonts}/space-grotesk/files/space-grotesk-latin-wght-normal.woff2);font-weight:300 700}}
@font-face{{font-family:JB;src:url(file://{fonts}/jetbrains-mono/files/jetbrains-mono-latin-wght-normal.woff2);font-weight:100 800}}
*{{box-sizing:border-box;margin:0}}body{{width:1600px;height:1000px;background:#080a09;color:#eef2ef;font:28px SG;border-left:10px solid #c6f36b;padding:50px 72px 36px;display:flex;flex-direction:column}}
.top,.foot{{display:flex;justify-content:space-between;font:24px JB;color:#8d9a93}}.top b{{color:#eef2ef;font-weight:500}}.top b i,h1 em{{color:#c6f36b;font-style:normal}}
h1{{font-size:52px;letter-spacing:-.02em;margin:24px 0 6px}}.sub{{color:#8d9a93}}.main{{flex:1;display:flex;flex-direction:column;justify-content:center}}
.note{{font-size:22px;color:#8d9a93;margin-bottom:20px}}.foot{{font-size:22px;border-top:1px solid #2a302d;padding-top:22px}}
.row{{display:grid;grid-template-columns:250px 1fr;align-items:center;height:var(--h)}}.row div{{display:flex;align-items:center;gap:16px;font-weight:700;font-size:32px}}
.row i{{flex:none;height:calc(var(--h) - 20px);background:#56635c;border-radius:0 4px 4px 0;min-width:6px}}.row i.a{{background:#c6f36b}}
table{{border-collapse:separate;border-spacing:4px;width:100%}}th{{font-weight:500;text-align:left;font-size:26px}}thead th{{text-align:center;color:#8d9a93;padding-bottom:6px}}
td{{text-align:center;height:58px;border-radius:5px;font-weight:600;font-size:27px}}"""


def draw(name, tag, title, sub, main, note, foot):
    page = (f"<!doctype html><meta charset=utf-8><style>{CSS}</style><body><div class=top><b>nextgensda<i>_</i></b><span>{tag}</span></div><h1>{title}</h1>"
            f"<p class=sub>{sub}</p><div class=main>{main}</div><p class=note>{note}</p><div class=foot><span>nextgensda.com</span><span>{foot}</span></div>")
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / "c.html").write_text(page)
        subprocess.run(["google-chrome", "--headless=new", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files", f"--user-data-dir={t}/p",
                        "--window-size=1600,1000", f"--screenshot={t}/c.png", f"file://{t}/c.html"], check=True, capture_output=True)
        Image.open(t / "c.png").convert("RGB").save(out / f"{name}.webp", quality=90, method=6)


def bars(rows, h, wide=82):
    top = max(v for _, v, _, _ in rows)
    return "".join(f"<div class=row style='--h:{h}px'><span>{n}</span><div><i class='{'a' if hit else ''}' style='width:{v / top * wide:.1f}%'></i>{label}</div></div>" for n, v, label, hit in rows)


count = {(r["source_name"], r["theme"]): int(r["n"]) for r in d["themes"]}
cols, named = [REAL, "Google", "Reddit", "TikTok", "Instagram"], [t for t in THEMES if t != "Unclear"]
order = {c: sorted(named, key=lambda t: -count.get((c, t), 0)) for c in cols}


def cell(c, t):
    k = order[c].index(t) + 1
    a = {1: .95, 2: .6, 3: .35}.get(k, .04)
    return f"<td style='background:rgba(198,243,107,{a});color:{'#080a09' if a > .55 else '#eef2ef'}'>{k}</td>"


heat = "<table><thead><tr><th></th>" + "".join(f"<th>{'Real chats' if c == REAL else c}</th>" for c in cols) + "</tr></thead>" + "".join(
    f"<tr><th>{t}</th>" + "".join(cell(c, t) for c in cols) + "</tr>" for t in named) + "</table>"
total = {r["source_name"]: int(r["n"]) for r in d["labelled"]}
posts = sum(total[c] for c in cols[1:])
draw("themes", "AI: POSTS VS REAL USE", "Real chats: <em>questions</em>, writing, coding", "Rough ranking of subjects in each source. 1 is the most common.", heat,
     "The AI's subject labels are only roughly right, so neighbouring ranks could swap.", f"{total[REAL]:,} chats · {posts:,} posts and searches · Dec 2026")
split = {(r["source_name"], str(r["prompt_search"]) == "true"): int(r["v"]) / int(r["n"]) for r in d["visual_split"]}
real = float(next(r["visual_share"] for r in d["visual"] if r["source_name"] == REAL))
rows = sorted((v, s) for (s, flag), v in split.items() if not flag)[::-1]
draw("visual-share", "CHATGPT ONLY", f"Pictures: <em>{pct(real)}</em> of real chats, {pct(rows[-2][0])} to {pct(rows[0][0])} on three sites", "Share of texts about making a picture or video, from searches without the word “prompt”.",
     bars([(s, v, f"{pct(v)} <span style='color:#8d9a93;font-weight:400;font-size:26px'>{pct(split[s, True])} if it says “prompt”</span>", False) for v, s in rows] + [("Real chats", real, pct(real), True)], 84, 50),
     "Small samples: 59 to 123 texts per site. Reddit is too close to real chats to call.", "ChatGPT searches · Dec 2026")
tools = {}
for r in d["tools"]:
    tools[r["tool"]] = tools.get(r["tool"], 0) + int(r["posts"])
draw("tools-named", "40 TASK SEARCHES", "<em>ChatGPT</em> is still the name people use", "Reddit and Instagram posts naming each AI tool, from searches that didn't name one.",
     bars([(t, v, v, t == "ChatGPT") for t, v in sorted(tools.items(), key=lambda x: -x[1])], 68), "A post can name several tools.", "Reddit + Instagram · Dec 2026")
