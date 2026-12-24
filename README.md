# prompt-tracker

What prompts do people share, search for and sell, and how does that differ from what they
actually ask AI? Collected with [Apify](https://apify.com/nextgensda) actors built by this
project's author, stored as Delta tables in Databricks.

Status: pilot. Labels are model-generated and have not been checked against hand labels yet.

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
```

`sql/02_classify.sql.tmpl` labels a set of rows (run once per group of sources, in parallel);
`sql/03_labels.sql` joins the parts. Set `"enabled": false` on a source to skip it.

## Budget

`config/*.json` holds the caps. Each run is reserved at its maximum before launch and settled in
`data/ledger.jsonl` at the larger of list price and actual platform usage.

## Data handling

`data/` is never committed. Usernames stay in the bronze table and are not carried further.
