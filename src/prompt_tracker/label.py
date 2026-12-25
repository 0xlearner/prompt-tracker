"""Label everything not yet labelled: python3 -m prompt_tracker.label [shards] [reddit|wildchat]. Safe to stop and rerun.

With a source, it runs the second look (05_details) for that source instead."""
import json
import string
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from .collect import ROOT
from .sql import statements

# The first pass uses the model that agreed best with 200 hand-checked texts; it reasons first, so it needs more tokens.
FIRST, SECOND, LIMIT = ("databricks-qwen35-122b-a10b", 1500), ("databricks-meta-llama-3-3-70b-instruct", 300), 250
KINDS = {
    "reddit": ["choose_tool", "wrong_output", "need_prompt", "how_others_use", "getting_started", "setup_or_bug",
               "limits_cost", "got_worse", "blocked", "trust_privacy", "not_ai_help", "other"],
    "wildchat": ["explain", "solve", "write_new", "rewrite", "translate", "summarise", "write_code", "fix_code",
                 "advise", "brainstorm", "make_media", "chat", "other"]}


def shard(i, n, template, extra):
    done = 0
    model, max_tokens = SECOND if extra else FIRST
    while True:
        sql = template.substitute(model=model, max_tokens=max_tokens, shards=n, shard=i, limit=LIMIT, **extra)
        r = subprocess.run(["databricks", "experimental", "aitools", "tools", "query", statements(sql)[0],
                            "--profile", "prompt-tracker"], capture_output=True, text=True)
        if r.returncode:
            return done, r.stderr.strip()[-400:]
        added = int(json.loads(r.stdout)[0]["num_inserted_rows"])
        done += added
        if not added:  # finished, or only rows the model cannot label are left
            return done, None


def main():
    n, t0 = int(sys.argv[1]) if len(sys.argv) > 1 else 8, time.time()
    source = sys.argv[2] if len(sys.argv) > 2 else None
    extra = {"source": source, "kinds": json.dumps(KINDS[source])} if source else {}
    template = string.Template((ROOT / "sql" / ("05_details.sql.tmpl" if source else "02_classify.sql.tmpl")).read_text())
    with ThreadPoolExecutor(n) as pool:
        results = list(pool.map(lambda i: shard(i, n, template, extra), range(n)))
    print(f"labelled {sum(d for d, _ in results)} in {time.time() - t0:.0f}s")
    errors = [e for _, e in results if e]
    print("\n".join(errors[:2]))
    sys.exit(bool(errors))


if __name__ == "__main__":
    main()
