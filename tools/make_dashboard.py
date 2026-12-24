"""Write dashboards/prompt_trends.lvdash.json."""
import json
from pathlib import Path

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
layout = [
    text("title", 0, 3, "# What people post about AI vs. what they ask it\n", "\n",
         "Prompts and AI posts from Reddit, TikTok, Instagram, Facebook and Google, compared with real ChatGPT chats "
         "(WildChat, 2023-2025). Labels are AI-generated: a second AI reader agreed on 76% of themes and 88% of "
         "image/video calls in a 180-text check. No human check yet."),
    kpi("kpi-texts", "texts", "Texts labelled", 0, COUNT, "Repeated templates counted once"),
    kpi("kpi-real", "real_visual", "Real chats: image or video", 3, PCT | {"decimalPlaces": {"type": "max", "places": 1}}, "Share of ChatGPT messages"),
    kpi("kpi-google", "google_visual", "Google: image or video", 6, PCT, "ChatGPT searches only"),
    kpi("kpi-learning", "real_learning", "Real chats: learning", 9, PCT, "Learning and questions, the top theme"),
    widget("theme-map", "themes", ["source_name", "theme", "share"], "heatmap", 3, {
        "x": axis("source_name", "Source", {**CAT, "sort": {"by": "custom-order", "orderedValues": ORDER}}, axis={"hideTitle": True}),
        "y": axis("theme", "Theme", axis={"hideTitle": True}),
        "color": {"fieldName": "share", "displayName": "Share of source", "format": PCT, "scale": {**NUM, "colorRamp": {
            "mode": "custom-sequential", "start": "#E6F1FA", "end": "#0B4A7D"}}},
        "label": {"show": True}}, "What each source is about", (0, 6, 12, 7),
        "Share of texts within each source. Facebook reflects 15 chosen pages, many of them photo-prompt pages."),
    widget("visual-bar", "visual", ["source_name", "visual_share"], "bar", 3, {
        "x": axis("visual_share", "Image or video share", NUM, format=PCT),
        "y": axis("source_name", "Source", {**CAT, "sort": {"by": "custom-order", "orderedValues":
            ["TikTok", "Google", "Instagram", "Reddit", "Real ChatGPT chats"]}}, axis={"hideTitle": True}),
        "label": {"show": True}}, "ChatGPT only: how much is about images or video", (0, 13, 6, 6),
        "Likely an undercount for Google and social posts: many never say what is being made."),
    widget("tools-bar", "tools", ["tool", "posts", "source_name"], "bar", 3, {
        "x": axis("posts", "Posts naming the tool", NUM),
        "y": axis("tool", "Tool", {**CAT, "sort": {"by": "custom-order", "orderedValues":
            ["ChatGPT", "Claude", "Gemini", "Midjourney", "Grok", "Copilot", "Perplexity", "DeepSeek"]}}, axis={"hideTitle": True}),
        "color": axis("source_name", "Source")}, "AI tools people name", (6, 13, 6, 6),
        "Posts found by topic, such as 'resume prompt', so no tool was searched for."),
    widget("related", "related", ["phrase", "kind", "found_on_searches"], "table", 2, {"columns": [
        {"fieldName": "phrase", "displayName": "Phrase"}, {"fieldName": "kind", "displayName": "Where Google shows it"},
        {"fieldName": "found_on_searches", "displayName": "Searches it appeared on"}]},
        "What people also search for on Google", (0, 19, 12, 8), "From 119 Google results pages about AI prompts, US, December 2026"),
]
ds = {
    "kpis": "SELECT (SELECT count(*) FROM gold_items) AS texts, "
            "max(IF(source_name = 'Real ChatGPT chats', visual_share, NULL)) AS real_visual, "
            "max(IF(source_name = 'Google', visual_share, NULL)) AS google_visual, "
            "(SELECT max(share) FROM gold_theme_share WHERE source_name = 'Real ChatGPT chats' AND theme = 'Learning and questions') "
            "AS real_learning FROM gold_visual_share ",
    "themes": "SELECT source_name, theme, share, n FROM gold_theme_share WHERE theme <> 'Unclear' ",
    "visual": "SELECT source_name, visual_share, n FROM gold_visual_share ORDER BY visual_share DESC ",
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
