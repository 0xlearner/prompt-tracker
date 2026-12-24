"""Label everything not yet labelled: python3 -m prompt_tracker.label [shards]. Safe to stop and rerun."""
import json
import string
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from .collect import ROOT
from .sql import statements

MODEL, LIMIT = "databricks-meta-llama-3-3-70b-instruct", 250


def shard(i, n, template):
    done = 0
    while True:
        sql = template.substitute(model=MODEL, max_tokens=300, shards=n, shard=i, limit=LIMIT)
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
    template = string.Template((ROOT / "sql" / "02_classify.sql.tmpl").read_text())
    with ThreadPoolExecutor(n) as pool:
        results = list(pool.map(lambda i: shard(i, n, template), range(n)))
    print(f"labelled {sum(d for d, _ in results)} in {time.time() - t0:.0f}s")
    errors = [e for _, e in results if e]
    print("\n".join(errors[:2]))
    sys.exit(bool(errors))


if __name__ == "__main__":
    main()
