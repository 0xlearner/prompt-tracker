"""Write dashboards/prompt_trends.lvdash.json."""
import json
from pathlib import Path

from build_reports import ASK, STUCK

PCT = {"type": "number-percent", "decimalPlaces": {"type": "max", "places": 0}}
CAT, NUM = {"type": "categorical"}, {"type": "quantitative"}


def text(name, y, h, *lines):
    return {"widget": {"name": name, "multilineTextboxSpec": {"lines": list(lines)}},
            "position": {"x": 0, "y": y, "width": 12, "height": h}}


def widget(name, ds, fields, kind, version, enc, title, pos, desc=None, **spec):
    frame = {"showTitle": True, "title": title}
    if desc:
        frame |= {"showDescription": True, "description": desc}
    return {"widget": {"name": name, "queries": [{"name": "main_query", "query": {
        "datasetName": ds, "fields": [{"name": f, "expression": f"`{f}`"} for f in fields], "disaggregated": True}}],
        "spec": {"version": version, "widgetType": kind, "encodings": enc, "frame": frame, **spec}},
        "position": dict(zip(("x", "y", "width", "height"), pos))}


def kpi(name, field, title, x, fmt, desc):
    return widget(name, "kpis", [field], "counter", 2, {"value": {"fieldName": field, "displayName": title, "format": fmt}},
                  title, (x, 3, 3, 3), desc)


def axis(field, label, scale=CAT, **kw):
    return {"fieldName": field, "displayName": label, "scale": scale, **kw}


COUNT = {"type": "number-plain"}
ORDER = ["Real ChatGPT chats", "Google", "Reddit", "TikTok", "Instagram", "Facebook"]
REAL, SEARCHES = "Real ChatGPT chats", ["Search says \"prompt\"", "Other searches", "Real chats"]


def ranked(name, title, pos, desc, names):
    return widget(name, name, ["label", "share"], "bar", 3, {
        "x": axis("share", "Share", NUM, format=PCT),
        "y": axis("label", "Kind", {**CAT, "sort": {"by": "custom-order", "orderedValues": names}}, axis={"hideTitle": True}),
        "label": {"show": True}}, title, pos, desc)


layout = [
    text("title", 0, 3, "# People share prompts for pictures. They ask AI to explain things.\n", "\n",
         "Posts and searches about AI from Reddit, TikTok, Instagram, Facebook and Google, compared with real ChatGPT chats "
         "(WildChat, 2023-2025). An AI labelled every text. I checked 100 at random without seeing its answers, and we agreed on "
         "picture or video for 91%. The AI misses some, so those shares are probably a little low, mostly on Google."),
    kpi("kpi-texts", "texts", "Texts labelled", 0, COUNT, "Repeated templates counted once"),
    kpi("kpi-real", "real_visual", "Real chats: picture or video", 3, PCT, "Share of real ChatGPT chats"),
    kpi("kpi-instagram", "instagram_visual", "Instagram: picture or video", 6, PCT, "ChatGPT searches without the word prompt"),
    kpi("kpi-explain", "explain", "Real chats: explain or answer", 9, PCT, "The most common request"),
    widget("visual-bar", "visual", ["source_name", "searches", "visual_share"], "bar", 3, {
        "x": axis("visual_share", "Picture or video share", NUM, format=PCT),
        "y": axis("source_name", "Source", {**CAT, "sort": {"by": "custom-order", "orderedValues":
            ["Google", "TikTok", "Instagram", "Reddit", REAL]}}, axis={"hideTitle": True}),
        "color": axis("searches", "Found by", {**CAT, "sort": {"by": "custom-order", "orderedValues": SEARCHES}, "mappings": [
            {"value": v, "color": c} for v, c in zip(SEARCHES, ("#0072B2", "#9AA5B1", "#D55E00"))]}),
        "label": {"show": True}}, "ChatGPT only: how much is about making a picture or video", (0, 6, 12, 7),
        "Searching for prompts brings up more pictures. The other searches found only 59 to 123 texts per site.", mark={"layout": "group"}),
    ranked("asks", "What people want done in real chats", (0, 13, 6, 8), "Each chat counts once, by its first request.",
           [v for k, v in ASK.items() if k != "other"]),
    ranked("stuck", "Where people get stuck", (6, 13, 6, 8), "Reddit posts asking for help with AI, leaving out searches that say prompt.",
           [STUCK[k][0] for k in ("wrong_output", "getting_started", "setup_or_bug", "choose_tool", "how_others_use", "need_prompt",
                               "limits_cost", "blocked", "trust_privacy", "got_worse")]),
    widget("theme-map", "themes", ["source_name", "theme", "place"], "heatmap", 3, {
        "x": axis("source_name", "Source", {**CAT, "sort": {"by": "custom-order", "orderedValues": ORDER}}, axis={"hideTitle": True}),
        "y": axis("theme", "Subject", axis={"hideTitle": True}),
        "color": {"fieldName": "place", "displayName": "Rank", "format": COUNT, "scale": {**NUM, "colorRamp": {
            "mode": "custom-sequential", "start": "#0B4A7D", "end": "#E6F1FA"}}},
        "label": {"show": True}}, "Rough ranking of subjects in each source (1 = most common)", (0, 21, 12, 7),
        "Ranks, not percentages: the AI and I agreed on only 52% of subjects in a first check. Facebook is 15 chosen pages."),
    widget("tools-bar", "tools", ["tool", "posts", "source_name"], "bar", 3, {
        "x": axis("posts", "Posts naming the tool", NUM),
        "y": axis("tool", "Tool", {**CAT, "sort": {"by": "custom-order", "orderedValues":
            ["ChatGPT", "Claude", "Gemini", "Midjourney", "Grok", "Copilot", "Perplexity", "DeepSeek"]}}, axis={"hideTitle": True}),
        "color": axis("source_name", "Source")}, "AI tools people name", (0, 28, 12, 6),
        "Posts found by topic, such as 'resume prompt', so no tool was searched for."),
    widget("related", "related", ["phrase", "kind", "found_on_searches"], "table", 2, {"columns": [
        {"fieldName": "phrase", "displayName": "Phrase"}, {"fieldName": "kind", "displayName": "Where Google shows it"},
        {"fieldName": "found_on_searches", "displayName": "Searches it appeared on"}]},
        "What people also search for on Google", (0, 34, 12, 8), "From 119 Google results pages about AI prompts, US, December 2026"),
]
def named(col, names):
    return "CASE " + col + "".join(" WHEN '{}' THEN '{}'".format(k, v.replace("'", "\\'")) for k, v in names.items()) + " END"


HAS_PROMPT = "exists(found_by, f -> lower(f) LIKE '%prompt%')"
ds = {
    "kpis": "SELECT (SELECT count(*) FROM gold_items) AS texts, "
            f"(SELECT max(visual_share) FROM gold_visual_share WHERE source_name = '{REAL}') AS real_visual, "
            "(SELECT avg(IF(output_type IN ('image', 'video'), 1, 0)) FROM gold_items WHERE ask AND neutral_arm AND chatgpt_only "
            "AND source = 'instagram' AND exists(found_by, f -> lower(f) NOT LIKE '%prompt%')) AS instagram_visual, "
            "(SELECT sum(IF(kind = 'explain', n, 0)) / sum(n) FROM gold_details WHERE source = 'wildchat') AS explain ",
    "visual": "SELECT source_name, searches, avg(IF(output_type IN ('image', 'video'), 1, 0)) AS visual_share, count(*) AS n FROM ("
              "SELECT source_name, output_type, explode(IF(source = 'wildchat', array('Real chats'), array_distinct(transform(found_by, "
              "f -> IF(lower(f) LIKE '%prompt%', 'Search says \"prompt\"', 'Other searches'))))) AS searches FROM gold_items "
              "WHERE ask AND neutral_arm AND chatgpt_only AND source <> 'facebook') GROUP BY 1, 2 ",
    "asks": f"SELECT {named('kind', {k: v for k, v in ASK.items() if k != 'other'})} AS label, sum(n) / (SELECT sum(n) FROM gold_details "
            "WHERE source = 'wildchat') AS share FROM gold_details WHERE source = 'wildchat' AND kind <> 'other' GROUP BY 1 ORDER BY 2 DESC ",
    "stuck": f"SELECT {named('kind', {k: v[0] for k, v in STUCK.items()})} AS label, count(*) / sum(count(*)) OVER () AS share "
             "FROM gold_items g JOIN details d USING (text_id) WHERE g.source = 'reddit' AND g.signal = 'help_request' "
             f"AND d.kind NOT IN ('not_ai_help', 'other') AND NOT {HAS_PROMPT} GROUP BY 1 ORDER BY 2 DESC ",
    "themes": "SELECT source_name, theme, row_number() OVER (PARTITION BY source_name ORDER BY n DESC, theme) AS place "
              "FROM gold_theme_share WHERE theme <> 'Unclear' ",
    "tools": "SELECT tool, source_name, posts FROM gold_tool_mentions ORDER BY posts DESC ",
    "related": "SELECT phrase, kind, found_on_searches FROM gold_related_searches ORDER BY found_on_searches DESC, phrase "}
out = {"datasets": [{"name": k, "displayName": k, "queryLines": [v]} for k, v in ds.items()],
       "pages": [{"name": "main", "displayName": "Prompt trends", "pageType": "PAGE_TYPE_CANVAS", "layoutVersion": "GRID_V1",
                  "layout": layout}],
       "uiSettings": {"theme": {
           "canvasBackgroundColor": {"light": "#FAFBFC", "dark": "#1F272D"},
           "widgetBackgroundColor": {"light": "#FFFFFF", "dark": "#11171C"},
           "widgetBorderColor": {"light": "#FFFFFF", "dark": "#11171C"},
           "fontColor": {"light": "#11171C", "dark": "#E8ECF0"}, "selectionColor": {"light": "#2272B4", "dark": "#8ACAFF"},
           "visualizationColors": ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#D55E00"], "widgetHeaderAlignment": "LEFT"}}}
root = Path(__file__).resolve().parents[1]
(root / "dashboards" / "prompt_trends.lvdash.json").write_text(json.dumps(out, indent=1) + "\n")
for v in ds.values():
    print(v)
