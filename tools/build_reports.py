"""Build the GitHub Pages reports: docs/index.html (prompt trends) and docs/actors.html (scraper benchmark).

    python3 tools/build_reports.py            # rebuild from docs/data.json
    python3 tools/build_reports.py --refresh  # pull fresh figures from Databricks and the run ledger first
"""
import html
import json
import math
import subprocess
import sys
from pathlib import Path

import bait

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "data.json"
G = "workspace.prompt_tracker"
REAL = "Real ChatGPT chats"
SOURCES = [REAL, "Google", "Reddit", "TikTok", "Instagram", "Facebook"]
THEMES = ["Learning and questions", "Writing and language", "Coding and data", "Work and selling", "Personal life",
          "Images and design", "Video", "Prompting tips", "Unclear"]
QUERIES = {
    "labelled": f"SELECT source_name, count(*) AS n FROM {G}.gold_items GROUP BY 1",
    "themes": f"SELECT source_name, theme, n, share FROM {G}.gold_theme_share",
    "visual": f"SELECT source_name, n, visual_share, unclear_share FROM {G}.gold_visual_share",
    "tools": f"SELECT source_name, tool, posts FROM {G}.gold_tool_mentions",
    "related": f"SELECT phrase, found_on_searches AS n FROM {G}.gold_related_searches "
               "WHERE kind = 'People also search for' ORDER BY n DESC, phrase LIMIT 12",
    "asks": f"SELECT category, kind, n FROM {G}.gold_details WHERE source = 'wildchat'",
    # Searches with "prompt" in them mostly find people asking for prompts, so they are left out here.
    "stuck": f"SELECT d.kind, count(*) AS n FROM {G}.gold_items g JOIN {G}.details d USING (text_id) WHERE g.source = 'reddit' "
             "AND g.signal = 'help_request' AND d.kind <> 'not_ai_help' AND NOT exists(g.found_by, f -> lower(f) LIKE '%prompt%') GROUP BY 1",
    "full_prompt": f"SELECT source_name, count(*) AS n, count_if(signal = 'full_prompt') AS full FROM {G}.gold_items "
                   "WHERE ask AND source IN ('instagram', 'tiktok') GROUP BY 1"}

COLUMNS = {"labelled": ["source_name", "n"], "themes": ["source_name", "theme", "n", "share"],
           "visual": ["source_name", "n", "visual_share", "unclear_share"], "tools": ["source_name", "tool", "posts"],
           "related": ["phrase", "n"], "asks": ["category", "kind", "n"], "stuck": ["kind", "n"],
           "full_prompt": ["source_name", "n", "full"]}

# Example requests are paraphrased from real texts, never quoted.
ASK = {"explain": "Explain or answer something", "write_new": "Write something new", "summarise": "Summarise or pull out facts",
       "translate": "Translate", "rewrite": "Fix or reword my text", "write_code": "Write code", "chat": "Chat or role-play",
       "fix_code": "Fix or explain code", "advise": "Give advice", "solve": "Solve a problem", "brainstorm": "Give ideas or lists",
       "make_media": "Make or describe media", "other": "Something else"}
TOPICS = [
    ("education_research", "Studying", ["Write a literature review on high cholesterol and tumours", "What does a cell have that a protocell didn't?", "Explain reductionism in the psychology of deception"]),
    ("coding_data", "Coding", ["How do I calculate wind shear in Python?", "Suggest a good name for this variable", "Help me fix a Git merge problem"]),
    ("writing_storytelling", "Writing", ["Turn this email into professional Portuguese", "Write a review of this novel without spoilers", "Give my character a backstory"]),
    ("general_question", "Everyday questions", ["What does a front mean in a mafia operation?", "What's the closest German name to Kyrill?", "What's the weather today?"]),
    ("business_productivity", "Office work", ["Write an email asking about my shipment", "What does a co-working space manager do?", "Find a politer way to say we couldn't reach you by phone"]),
    ("translation_language", "Languages", ["Translate this recipe", "Put this message into English", "How do you spell this word?"]),
    ("career_jobs", "Job hunting", ["Edit my resume", "Write a job application letter", "Write a self-introduction in Japanese"]),
    ("ecommerce_product", "Selling products", ["Write a fun sales post for hot dogs", "Write an SEO title and description", "Where can I buy brand-name bags?"]),
    ("health_wellness", "Health", ["Which shampoos have no SLS?", "What are the side effects of theanine?", "Can meditation make up for lost sleep?"]),
    ("personal_life", "Personal life", ["What's the purpose of life?", "How many socks should I own?", "Recommend songs like this one"]),
    ("finance_investing", "Money", ["What are the pros and cons of this loan?", "What's the best way to trade crypto short-term?", "Help me build a trading bot"])]
STUCK = {
    "wrong_output": ("The result isn't what I asked for", "I said to add a cap and change nothing else. It keeps changing other things."),
    "how_others_use": ("How do other people use it?", "I feel behind. What does everyone else do with Copilot?"),
    "getting_started": ("Where do I start?", "There are so many ads and plug-ins. Where does a beginner begin?"),
    "setup_or_bug": ("It's broken, or I can't set it up", "It works for a minute or two, then stops."),
    "choose_tool": ("Which tool should I pick?", "What do you all use to write captions?"),
    "need_prompt": ("I need a prompt for this", "Does anyone have a good prompt for study notes?"),
    "limits_cost": ("Limits and cost", "How do I make my tokens last longer?"),
    "blocked": ("It refuses or blocks me", "Why was my image prompt rejected?"),
    "trust_privacy": ("Is it private or allowed?", "Can my employer see what I type into Copilot?"),
    "got_worse": ("It got worse", "It used to give long answers. Now they're short.")}


def refresh():
    r = subprocess.run(["databricks", "experimental", "aitools", "tools", "query", "--output", "json", *QUERIES.values(),
                        "--profile", "prompt-tracker"], capture_output=True, text=True, check=True)
    out = {}
    for key, res in zip(QUERIES, json.loads(r.stdout)):
        assert res["state"] == "SUCCEEDED", res
        out[key] = [dict(zip(COLUMNS[key], row)) for row in res["rows"]]
    out["bait"] = bait.count()
    # Public figures only: list prices and speed. What runs cost the actors' owner stays out of the report.
    runs = [json.loads(x) for x in (ROOT / "data" / "ledger.jsonl").read_text().splitlines()]
    out["runs"] = [{"actor": r["actor"].split("/")[1], "job": r.get("job", r["source"]), "phase": r["phase"],
                    "items": r["items"], "secs": round(r["run_secs"]), "list_price_usd": round(r["list_price_usd"], 5),
                    "ok": r["status"] == "SUCCEEDED"} for r in runs if r["phase"] != "probe"]
    DATA.write_text(json.dumps(out, indent=1) + "\n")


def wilson(p, n, z=1.96):
    c, d = p + z * z / (2 * n), 1 + z * z / n
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - h) / d, (c + h) / d


e = html.escape
pct = lambda x: "<1%" if 0 < x < 0.005 else f"{x:.0%}"

CSS = """:root{color-scheme:light;--bg:#f7f8f9;--card:#fff;--ink:#191919;--mute:#5c5f63;--line:#e2e4e7;--s1:#257de0;--s2:#f47230;--s0:#b9bec5}
@media(prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#111213;--card:#191919;--ink:#efefef;--mute:#a5a7aa;--line:#303236;--s1:#338ced;--s2:#e76624;--s0:#5d6268}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.6 system-ui,sans-serif}
main{max-width:920px;margin:0 auto;padding:32px 16px 64px}nav{display:flex;flex-wrap:wrap;gap:8px 20px;font-size:15px;margin-bottom:36px}
a{color:var(--s1)}nav [aria-current]{color:var(--ink);font-weight:600;text-decoration:none}
h1{font-size:clamp(28px,5vw,42px);line-height:1.15;letter-spacing:-.02em;margin:0 0 12px;text-wrap:balance}h2{font-size:24px;line-height:1.25;margin:48px 0 8px}
p{max-width:68ch}.lead{font-size:19px;color:var(--mute)}.note{font-size:14px;color:var(--mute)}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:20px;margin:18px 0;overflow-x:auto}
.card h3{font-size:16px;margin:0 0 2px}.card>.note{margin:0 0 14px}
table{border-collapse:collapse;width:100%;font-size:15px;font-variant-numeric:tabular-nums}th,td{padding:8px 10px;text-align:left;border-bottom:1px solid var(--line)}
th{font-weight:600;font-size:14px;vertical-align:bottom}td.n,th.n{text-align:right}
.heat td{text-align:center;border:2px solid var(--card);border-radius:5px}.heat th{border:0}.heat th.n{text-align:center}
.bars{display:grid;grid-template-columns:minmax(110px,max-content) 1fr;gap:10px 14px;align-items:center;font-size:15px}
.bar{display:flex;align-items:center;gap:8px;min-width:0}.bar i{display:block;flex:none;height:18px;border-radius:0 4px 4px 0;background:var(--s1);min-width:2px}
.bar i.b{background:var(--s2)}.bar i.g{background:var(--s0)}.bar i+i{margin-left:-6px}.bar span{line-height:1.3}.bar b{white-space:nowrap}.bar small{color:var(--mute)}
.key{display:flex;flex-wrap:wrap;gap:4px 18px;font-size:14px;margin-bottom:12px}.key i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}
li{margin:6px 0;max-width:68ch}[title]{cursor:default}
.big{display:flex;flex-wrap:wrap;gap:4px 18px;align-items:center}.big b{font-size:52px;line-height:1.1;letter-spacing:-.03em}.big span{flex:1 1 260px}
.guess output{font-size:32px;font-weight:700;display:block}.guess input{width:100%;accent-color:var(--s1);height:32px}
button,select{font:inherit;color:var(--ink);background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:8px 14px;min-height:44px;max-width:100%}
button{background:#1f69bd;color:#fff;border-color:transparent;cursor:pointer}:focus-visible{outline:3px solid var(--s2);outline-offset:2px}
.quotes{list-style:none;padding:0;margin:0 0 18px}.quotes li{border-left:3px solid var(--s1);padding:2px 0 2px 12px}
.stuck{list-style:none;padding:0;margin:0}.stuck li{max-width:none;padding:12px 0;margin:0;border-top:1px solid var(--line)}.stuck li:first-child{border:0}
.stuck p{margin:4px 0 0;color:var(--mute);font-size:15px}.stuck .bar{margin-top:6px}
summary{cursor:pointer;font-weight:600;font-size:18px;padding:12px 0}.topic+.note,.topic .bars{margin-bottom:16px}#pick{margin-top:0}"""


def page(title, desc, current, body):
    links = [("index.html", "What people ask AI"), ("actors.html", "How the scrapers did")]
    nav = "".join(f'<a href="{h}"{" aria-current=page" if h == current else ""}>{t}</a>' for h, t in links)
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{e(title)}</title><meta name="description" content="{e(desc)}"><style>{CSS}</style></head><body><main>'
            f'<nav>{nav}<a href="https://nextgensda.com">nextgensda.com</a></nav>{body}</main></body></html>\n')


def bar(width, label, cls="", tip=""):
    return f'<div class="bar" title="{e(tip)}"><i class="{cls}" style="width:{width:.1f}%"></i><span>{label}</span></div>'


def trends(d):
    n = {r["source_name"]: int(r["n"]) for r in d["labelled"]}
    share = {(r["source_name"], r["theme"]): (float(r["share"]), int(r["n"])) for r in d["themes"]}
    top = max(s for s, _ in share.values())
    heat = "".join(f"<tr><th scope=row>{t}</th>" + "".join(
        (lambda s, k: f'<td title="{e(src)}: {k:,} texts" style="background:color-mix(in srgb,var(--s1) {s / top * 65:.0f}%,var(--card))">{pct(s)}</td>')(
            *share.get((src, t), (0, 0))) for src in SOURCES) + "</tr>" for t in THEMES)
    base = {s: sum(k for (a, _), (_, k) in share.items() if a == s) for s in SOURCES}
    vis = sorted(((r["source_name"], float(r["visual_share"]), int(r["n"]), float(r["unclear_share"])) for r in d["visual"] if r["source_name"] != "Facebook"),
                 key=lambda x: -x[1])
    vbars = "".join(f"<div>{e(s)}</div><div class=bar title=\"{e(s)}: {p:.1%} picture or video, {u:.1%} can't tell, of {k:,}\"><i class='{'b' if s == REAL else ''}' style='width:{p * 80:.1f}%'></i>"
                    f"<i class=g style='width:{u * 80:.1f}%'></i><span><b>{p:.0%}</b> <small>+ {u:.0%} can't tell</small></span></div>" for s, p, k, u in vis)
    vrange = "; ".join(f"{s} {wilson(p, k)[0]:.0%}–{wilson(p, k)[1]:.0%} ({k:,} texts)" for s, p, k, _ in vis)
    tools = {}
    for r in d["tools"]:
        tools.setdefault(r["tool"], {})[r["source_name"]] = int(r["posts"])
    rank = sorted(tools.items(), key=lambda x: -sum(x[1].values()))
    big = sum(rank[0][1].values())
    tbars = "".join(f"<div>{t}</div><div class=bar title='{t}: Reddit {v.get('Reddit', 0)}, Instagram {v.get('Instagram', 0)}'>"
                    f"<i style='width:{sum(v.values()) / big * 78:.1f}%'></i><span><b>{sum(v.values()):,}</b></span></div>" for t, v in rank)
    rel = "".join(f"<tr><td>{e(r['phrase'])}</td><td class=n>{r['n']}</td></tr>" for r in d["related"])
    total = sum(n.values())
    rs = lambda t: share[(REAL, t)][0]
    seen = {s: p for s, p, *_ in vis}
    b = {r["source_name"]: r for r in d["bait"]}
    ig, tt = b["Instagram"], b["TikTok"]
    full = next(int(r["full"]) / int(r["n"]) for r in d["full_prompt"] if r["source_name"] == "Instagram")
    # What people ask for, overall and per topic
    topics = {"all": {}}
    for r in d["asks"]:
        for key in ("all", r["category"]):
            topics.setdefault(key, {}).setdefault(r["kind"], 0)
            topics[key][r["kind"]] += int(r["n"])
    def asks(key, limit):
        k = topics[key]
        rows = sorted(((v, ASK[x]) for x, v in k.items() if x != "other"), reverse=True)[:limit]
        return "".join(f"<div>{name}</div>" + bar(v / rows[0][0] * 72, f"<b>{pct(v / sum(k.values()))}</b>", tip=f"{v:,} of {sum(k.values()):,}") for v, name in rows)
    panels = "".join(f'<div class=topic data-t="{key}"><h3>{name}: {sum(topics[key].values()):,} chats</h3><p class=note>People asked things like:</p>'
                     f'<ul class=quotes>{"".join(f"<li>{e(q)}</li>" for q in qs)}</ul><p class=note>What they wanted done, top four:</p><div class=bars>{asks(key, 4)}</div></div>'
                     for key, name, qs in TOPICS)
    options = "".join(f'<option value="{key}">{name}</option>' for key, name, _ in TOPICS)
    sn = sum(int(r["n"]) for r in d["stuck"])
    srank = sorted(((int(r["n"]), r["kind"]) for r in d["stuck"] if r["kind"] in STUCK), reverse=True)
    stuck = "".join(f"<li><b>{STUCK[k][0]}</b>" + bar(v / srank[0][0] * 72, f"<b>{pct(v / sn)}</b>", tip=f"{v} of {sn}") + f"<p>{e(STUCK[k][1])}</p></li>" for v, k in srank)
    real = round(seen[REAL] * 100)
    body = f"""<h1>People show off AI pictures. They ask it to explain things.</h1>
<p class=lead>I compared {total - n[REAL]:,} posts, comments and Google searches about AI with {n[REAL]:,} real ChatGPT conversations, to see what people show off, what they really ask, and where they get stuck.</p>
<div class="card guess" id=guess hidden><h3><label for=g>Take a guess: out of 100 real ChatGPT chats, how many ask for a picture or a video?</label></h3>
<output id=gv for=g>25</output><input id=g type=range min=0 max=100 value=25><p><button type=button id=gb>Show me</button></p><p id=ga role=status></p></div>
<h2>1. What people show off</h2>
<div class=card><h3>Share about making a picture or video, ChatGPT only</h3><p class=note>Limited to searches that named ChatGPT, so image tools like Midjourney can't tip the result.</p>
<div class=key><span><i style="background:var(--s1)"></i>Picture or video</span><span><i style="background:var(--s2)"></i>Same, in real chats</span><span><i style="background:var(--s0)"></i>Can't tell from the text</span></div>
<div class=bars>{vbars}</div><p class=note style="margin:14px 0 0">95% sampling ranges for picture or video: {vrange}.</p></div>
<p>Judging by posts and searches, AI looks far more visual than it is in real chats. Expect the true gap to differ from this one: the chats are older and mostly text, which lowers their number, and many captions don't say what they're making, which lowers theirs. On Instagram that's half of them.</p>
<h3>"Comment PROMPT and I'll send it"</h3>
<div class="card big"><b>{ig['bait'] / ig['posts']:.0%}</b><span>of the Instagram captions I collected ask you to comment a word to be sent something: a prompt, a guide or a link. That's {ig['bait']:,} of {ig['posts']:,} posts, from {ig['bait_accounts']} different accounts. On TikTok it was {tt['bait'] / tt['posts']:.0%}.</span></div>
<p>The prompt itself is much rarer. Only about {full:.0%} of Instagram posts about using AI had a full prompt in the caption, going by the AI labels. Some may put it in the picture or the comments, which I didn't read.</p>
<h2>2. What they really ask</h2>
<div class=card><h3>What people wanted done in {sum(topics['all'].values()):,} real chats</h3><p class=note>Each chat counts once, by its first request.</p><div class=bars>{asks('all', 12)}</div></div>
<p>By subject, learning and general questions came first ({rs('Learning and questions'):.0%}), then writing and language ({rs('Writing and language'):.0%}) and coding ({rs('Coding and data'):.0%}).</p>
<div class=card id=topics><p id=pick hidden><label for=t><b>Pick a subject to see what people ask</b></label><br><select id=t>{options}</select></p>{panels}
<p class=note>Examples are paraphrased and translated from real chats. Small subjects are rough.</p></div>
<h2>3. Where they get stuck</h2>
<div class=card><h3>What {sn} Reddit posts asking for help with AI were about</h3><p class=note>From searches like "Claude tips" and "how I use Gemini". The line under each is a paraphrased example.</p><ul class=stuck>{stuck}</ul></div>
<p>No single problem dominates, and the top five are close enough that their order could change with more posts. But getting AI to do what you asked comes up more than twice as often as needing a prompt. Searches containing the word "prompt" are left out here, because they mostly find people asking for prompts. "How I use" searches probably lift the second row a little.</p>
<h2>What I'd do with this</h2>
<ul><li><b>If you make AI content:</b> put the whole prompt in the post. On Instagram, few people do.</li>
<li><b>If you sell prompts:</b> "do this without changing anything else" is a bigger complaint than "I need a prompt". Sell control and examples of the result, not a longer list.</li>
<li><b>If you build AI tools:</b> don't plan from social media. Explaining, rewriting and translating are everyday jobs that rarely come up on Instagram or TikTok.</li>
<li><b>If you're new to AI:</b> start by asking it to explain something. It's the most common request in the real chats.</li></ul>
<p>These are my reading of the numbers, not something the data proves.</p>
<h2>All the figures</h2>
<details><summary>What each source is about</summary>
<div class=card><h3>Share of texts by theme</h3><p class=note>Each column adds up to 100%, give or take rounding. Darker means a bigger share.</p>
<table class=heat><thead><tr><th></th>{''.join(f'<th class=n scope=col>{s}</th>' for s in SOURCES)}</tr></thead><tbody>{heat}</tbody>
<tfoot><tr><th scope=row>Texts</th>{''.join(f'<th class=n>{base[s]:,}</th>' for s in SOURCES)}</tr></tfoot></table></div>
<p>Facebook covers 15 pages I chose, many of which exist to share photo prompts. Read that column as "prompt pages on Facebook", not Facebook as a whole.</p></details>
<details><summary>Which AI tools people name</summary>
<div class=card><h3>Reddit and Instagram posts that name each tool</h3><p class=note>From searches for a task, such as "resume and cover letter prompt", that never mentioned a tool. A post can name several.</p><div class=bars>{tbars}</div></div></details>
<details><summary>What people also search for on Google</summary>
<div class=card><h3>Google's "People also search for"</h3><p class=note>How many of 119 results pages about AI prompts suggested each phrase. US, December 2026.</p>
<table><thead><tr><th>Phrase</th><th class=n>Pages</th></tr></thead><tbody>{rel}</tbody></table></div>
<p>These show which phrases Google links together. They don't show how many people search for them.</p></details>
<h2>How it was done</h2>
<ul><li><b>Collection.</b> 24 December 2026. Searches for the same ten AI tools on Reddit, TikTok, Instagram and Google, plus 15 Facebook pages. The wording varied a little by site.</li>
<li><b>Real chats.</b> Random slices of <a href="https://huggingface.co/datasets/allenai/WildChat-4.8M">WildChat-4.8M</a>, conversations people agreed to share between 2023 and 2025 (ODC-BY).</li>
<li><b>Repeats.</b> Copies and near-identical templates count once. That includes scripts in the real chats that send the same request over and over, such as one company's support bot.</li>
<li><b>Comment bait.</b> Counted with a plain text rule, not AI: "comment" or similar, then a word in quotes or capitals, with an offer close by. All 40 matches checked on Instagram were real, and the rule misses some, so the true share is a little higher.</li>
<li><b>Labelling.</b> Llama 3.3 70B sorted every text. News, opinion and posts not about using AI were left out of the charts.</li></ul>
<h2>How far to trust it</h2>
<ul><li><b>The labels are a model's, and the subjects are rough.</b> A person checked 200 random texts, 40 each from real chats, Google, Reddit, TikTok and Instagram, without seeing the model's answers. They agreed on the subject only 52% of the time, so treat subject shares as a rough guide. They agreed on whether a picture or video was being made 82% of the time. The model found 45 such texts and the person found 72, so the picture and video shares are probably too low. Separately, a second AI labelled 180 texts without seeing the first one's answers. They agreed on the theme 76% of the time and on image or video 88% of the time. For the requests and the help topics, an AI spot check of 50 from each found about 4 in 5 fitted.</li>
<li><b>WildChat isn't all of ChatGPT.</b> Its users came to a free research chatbot, it ends in April 2025 and it has little image use by design.</li>
<li><b>Search results aren't a random sample</b> of what's on a platform. They're what its search chose to show.</li>
<li><b>Small groups are rough.</b> TikTok's ChatGPT-only figure rests on 128 posts.</li></ul>
<p><a href="data.json">Download the figures (JSON)</a></p>
<script>
const $=i=>document.getElementById(i),real={real};
$('guess').hidden=$('pick').hidden=false;
$('g').oninput=()=>$('gv').textContent=$('g').value;
$('gb').onclick=()=>{{const g=+$('g').value,d=Math.abs(g-real);$('ga').innerHTML='<b>About '+real+' in 100.</b> '+(d<=2?'Spot on.':'You said '+g+'.')+' For Google searches about ChatGPT it was {round(seen['Google'] * 100)} in 100.'}};
const show=()=>document.querySelectorAll('.topic').forEach(x=>x.hidden=x.dataset.t!==$('t').value);$('t').onchange=show;show();
</script>"""
    return page("What people show off, ask and get stuck on with AI", "Posts and searches about AI compared with real ChatGPT conversations.", "index.html", body)


ACTORS = [  # slug, name, unit, list price, max rows the settings allowed, public
    ("reddit-scraper", "Reddit", "posts and comments", "$1.00 posts, $0.40 comments", 700 + 5550 + 2350 + 3900 + 1950, True),
    ("instagram-scraper", "Instagram", "posts", "$0.40", 500 + 5900 + 1950, False),
    ("facebook-scraper", "Facebook", "posts", "$1.50", 500 + 1450, False),
    ("tiktok-scraper", "TikTok", "videos", "$0.18 ($0.25 from 3 January 2027)", 2500 + 1400, True)]


def actors(d):
    # TikTok: the two study jobs, rerun on build 0.1.12. Earlier TikTok runs stay in data.json.
    runs = [r for r in d["runs"] if r["actor"] != "tiktok-scraper" or r["phase"] == "tiktok_rerun"]
    agg = {}
    for slug, *_ in ACTORS:
        mine = [r for r in runs if r["actor"] == slug]
        agg[slug] = {k: sum(r[k] for r in mine) for k in ("items", "secs", "list_price_usd")} | {"runs": len(mine)}
    speed = {s: a["items"] / a["secs"] * 60 for s, a in agg.items()}
    link = lambda s, name, pub: f'<a href="https://apify.com/nextgensda/{s}">{name}</a>' if pub else f"{name} <small>(not released yet)</small>"
    rows = "".join(f"<tr><td>{link(s, name, pub)}</td><td class=n>{agg[s]['runs']}</td><td class=n>{agg[s]['items']:,}</td>"
                   f"<td>{price}</td><td class=n>${agg[s]['list_price_usd']:.2f}</td></tr>" for s, name, _, price, _, pub in ACTORS)
    fast = max(speed.values())
    sbars = "".join(f"<div>{name}</div>" + bar(speed[s] / fast * 74, f"<b>{speed[s]:,.0f}</b> <small>per minute</small>", tip=f"{agg[s]['items']:,} {unit} in {agg[s]['secs'] / 60:.0f} run-minutes")
                    for s, name, unit, *_ in sorted(ACTORS, key=lambda a: -speed[a[0]]))
    cover = sorted(((agg[s]["items"] / cap, name, agg[s]["items"], cap) for s, name, _, _, cap, _ in ACTORS), reverse=True)
    cbars = "".join(f"<div>{name}</div>" + bar(c * 74, f"<b>{c:.0%}</b> <small>{k:,} of {cap:,}</small>", tip=f"{name}: {k:,} of {cap:,}") for c, name, k, cap in cover)
    serp = [r for r in runs if r["job"].startswith("google_serp")]
    suggest = sum(r["list_price_usd"] for r in runs if r["job"] in ("google", "google_suggest"))
    mint = sum(r["list_price_usd"] for r in runs if r["job"] == "browser_worker")
    serp_cost = sum(r["list_price_usd"] for r in serp) + mint
    total = sum(r["list_price_usd"] for r in runs)
    items = sum(a["items"] for a in agg.values())
    body = f"""<h1>{items:,} posts and 480 Google pages for ${total:.2f}</h1>
<p class=lead>The <a href="index.html">AI prompt study</a> needed Reddit, TikTok, Instagram, Facebook and Google data in one day. This is what five scrapers returned, how fast, and at what price. "Posts" here includes comments and videos.</p>
<p><b>I built all five</b>, so read this as a maker's log rather than an independent review. The weak spots are here too.</p>
<h2>Price</h2>
<div class=card><table><thead><tr><th>Scraper</th><th class=n>Runs</th><th class=n>Items</th><th>Price per 1,000</th><th class=n>Total</th></tr></thead><tbody>{rows}</tbody></table></div>
<p class=note>Store prices on 24 December 2026, plus a $0.001 start fee per run. Prices for unreleased scrapers may change.</p>
<h2>Speed</h2>
<div class=card><h3>Items per minute of run time</h3><p class=note>Averaged over the runs in the table, at default speed settings.</p><div class=bars>{sbars}</div></div>
<p>I ran jobs side by side, so the wait was shorter than these numbers suggest. The longest single run, on TikTok, took 26 minutes because it was stuck on a slow proxy.</p>
<h2>How much of what I asked for came back</h2>
<div class=card><h3>Items returned, as a share of the maximum I set</h3><p class=note>The maximum is a ceiling, not a promise: many searches don't have that many results.</p><div class=bars>{cbars}</div></div>
<p>Every run ended as "succeeded", which says little on its own. Two things to know:</p>
<ul><li><b>TikTok holds up over long runs.</b> In a run of 80 searches, the first 10 found about 26 new videos each and the last 10 found 19. My first runs for the study faded towards the end, so I fixed the scraper (version 0.1.12) and ran the same searches again. The TikTok figures here are from those second runs.</li>
<li><b>Facebook depends on the page.</b> In the first test, 4 of 10 pages returned nothing, and some of the others mostly posted news.</li></ul>
<h2>Google, through chromint</h2>
<p><a href="https://apify.com/nextgensda/chromint-mcp">chromint</a> fetches pages rather than posts, so it isn't in the charts.</p>
<div class=card><table><thead><tr><th>Job</th><th class=n>Pages</th><th class=n>Worked</th><th class=n>Cost</th></tr></thead><tbody>
<tr><td>Autocomplete suggestions</td><td class=n>360</td><td class=n>360</td><td class=n>${suggest:.2f}</td></tr>
<tr><td>Results pages, for "People also search for"</td><td class=n>{sum(r['items'] for r in serp)}</td><td class=n>119</td><td class=n>${serp_cost:.2f}</td></tr></tbody></table></div>
<p>Results pages were challenged on datacenter addresses. They needed residential proxies and a browser session, which is included in the cost above. Proxy traffic is billed separately by Apify.</p>
<h2>What this doesn't show</h2>
<ul><li>It's one day and one topic. Speed and yield change with the site, the search and the time.</li><li>I didn't run other scrapers on the same searches, so there's no claim here that these are the fastest or cheapest.</li></ul>
<p><a href="data.json">Download the run figures (JSON)</a></p>"""
    return page(f"{items:,} posts and 480 Google pages for ${total:.2f}: how five scrapers did", "Price, speed and yield of five Apify scrapers in one study.", "actors.html", body)


if __name__ == "__main__":
    if "--refresh" in sys.argv:
        refresh()
    d = json.loads(DATA.read_text())
    (ROOT / "docs" / "index.html").write_text(trends(d))
    (ROOT / "docs" / "actors.html").write_text(actors(d))
    (ROOT / "docs" / ".nojekyll").touch()
    print("built docs/index.html and docs/actors.html")
