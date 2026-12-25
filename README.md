# prompt-tracker

What prompts do people share, search for and sell, and how does that differ from what they
actually ask AI? Collected with [Apify](https://apify.com/nextgensda) actors built by this
project's author, stored as Delta tables in Databricks.

Status: first full run (December 2026). Labels are model-generated. I personally checked 200 random labels without
seeing the model's answers. We agreed on whether a picture or video is being made for 82%, and on the subject for 52%.
After I rewrote the instructions and relabelled everything with a different model, picture/video agreement on the same
200 texts rose to 90%. A check on 100 new texts is next. Subjects stay a rough guide, so the report ranks them instead of
giving percentages.

## Run

Needs Python 3.11+, the Apify CLI (`apify login`, or `APIFY_TOKEN`) and the Databricks CLI
with a `prompt-tracker` profile.

```bash
export PYTHONPATH=src
python3 -m unittest discover -s tests
python3 -m prompt_tracker.collect config/pilot.json            # all sources, in parallel
python3 -m prompt_tracker.collect config/pilot.json reddit     # one source
databricks fs cp -r data/raw dbfs:/Volumes/workspace/prompt_tracker/landing/raw --overwrite -p prompt-tracker
databricks fs cp data/ledger.jsonl dbfs:/Volumes/workspace/prompt_tracker/landing/ledger/ledger.jsonl --overwrite -p prompt-tracker
python3 -m prompt_tracker.sql sql/01_bronze_silver.sql
python3 -m prompt_tracker.sql sql/00_labels_table.sql
python3 -m prompt_tracker.sql sql/04_details_table.sql
python3 -m prompt_tracker.label 8                               # resumable; labels only what is new
python3 -m prompt_tracker.label 4 reddit                        # what help requests are stuck on (after the line above)
python3 -m prompt_tracker.label 4 wildchat                      # what real chats want done
python3 -m prompt_tracker.sql sql/03_gold.sql
python3 tools/make_dashboard.py                                 # dashboards/prompt_trends.lvdash.json
```

After collecting Google results pages, run `python3 -m prompt_tracker.serp` before uploading: it extracts
"People also ask" and "People also search for". Set `"enabled": false` on a source to skip it.

## Check the labels by hand

```bash
python3 tools/check_labels.py sample   # once: 100 new random texts, 20 per source
python3 tools/check_labels.py          # answer at http://127.0.0.1:8765, with the AI's labels hidden
python3 tools/check_labels.py score    # agreement per source, for each round of checking
```

If agreement is low, change the prompt in `sql/02_classify.sql.tmpl`, relabel, and check a new sample, not the same one.

## Budget

`config/*.json` holds the caps. Each run is reserved at its maximum before launch and settled in
`data/ledger.jsonl` at the larger of list price and actual platform usage.

## Data handling

`data/` is never committed. Usernames stay in the bronze table and are not carried further.

## Reports

`docs/` holds two static pages, ready for GitHub Pages (branch `main`, folder `/docs`):

- `docs/index.html`: what people post and search about AI, compared with real ChatGPT chats
- `docs/actors.html`: price, speed and yield of the scrapers used

`python3 tools/build_reports.py --refresh` pulls new figures and rebuilds both. The written findings, dates and check
results in `tools/build_reports.py` are fixed text, so review them after a refresh.
`tools/make_article_charts.py` draws the blog article's charts from the same `docs/data.json`.
