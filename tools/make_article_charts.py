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
.row i{{height:calc(var(--h) - 20px);background:#56635c;border-radius:0 4px 4px 0;min-width:6px}}.row i.a{{background:#c6f36b}}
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


def bars(rows, h):
    top = max(v for _, v, _, _ in rows)
    return "".join(f"<div class=row style='--h:{h}px'><span>{n}</span><div><i class='{'a' if hit else ''}' style='width:{v / top * 82:.1f}%'></i>{label}</div></div>" for n, v, label, hit in rows)


share = {(r["source_name"], r["theme"]): float(r["share"]) for r in d["themes"]}
cols = [REAL, "Google", "Reddit", "TikTok", "Instagram"]


def cell(v):
    a = min(v / 0.38, 1)
    return f"<td style='background:rgba(198,243,107,{a * .95 + .03:.2f});color:{'#080a09' if a > .55 else '#eef2ef'}'>{pct(v)}</td>"


heat = "<table><thead><tr><th></th>" + "".join(f"<th>{'Real chats' if c == REAL else c}</th>" for c in cols) + "</tr></thead>" + "".join(
    f"<tr><th>{t}</th>" + "".join(cell(share.get((c, t), 0)) for c in cols) + "</tr>" for t in THEMES if t != "Unclear") + "</table>"
draw("themes", "AI: POSTS VS REAL USE", "<em>75%</em> of real chats: learning, writing, coding", "Share of texts by theme, for each source.", heat,
     "Columns add up to slightly under 100%: a few texts were unclear.", "3,234 chats · 9,777 posts and searches · Dec 2026")
vis = sorted((r for r in d["visual"] if r["source_name"] != "Facebook"), key=lambda r: -float(r["visual_share"]))
draw("visual-share", "CHATGPT ONLY", "Pictures: <em>2%</em> of real chats, 19–24% on social and Google", "Share of texts about making images or video. Searches that named ChatGPT only.",
     bars([("Real chats" if r["source_name"] == REAL else r["source_name"], float(r["visual_share"]), pct(float(r["visual_share"])), r["source_name"] == REAL) for r in vis], 84),
     "Real chats are from 2023 to April 2025 and mostly text, so today's share is probably higher.", " · ".join(f"{'Chats' if r['source_name'] == REAL else r['source_name']} {int(r['n']):,}" for r in vis))
tools = {}
for r in d["tools"]:
    tools[r["tool"]] = tools.get(r["tool"], 0) + int(r["posts"])
draw("tools-named", "40 TASK SEARCHES", "<em>ChatGPT</em> is still the name people use", "Reddit and Instagram posts naming each AI tool, from searches that didn't name one.",
     bars([(t, v, v, t == "ChatGPT") for t, v in sorted(tools.items(), key=lambda x: -x[1])], 68), "A post can name several tools.", "Reddit + Instagram · Dec 2026")
