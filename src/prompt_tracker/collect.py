"""Run every enabled source in parallel; write raw JSONL and the run ledger.

    PYTHONPATH=src python3 -m prompt_tracker.collect config/pilot.json [source ...]
"""
import json
import random
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from . import apify
from .budget import Budget

ROOT = Path(__file__).resolve().parents[2]


def expand(value, engines, tasks=()):
    """A "{engine}" or "{task}" string inside a list becomes one entry per engine or task."""
    if isinstance(value, dict):
        return {k: expand(v, engines, tasks) for k, v in value.items()}
    if isinstance(value, list):
        out = []
        for v in value:
            if isinstance(v, str) and "{engine" in v:
                out += [v.format(engine=e, engine_q=urllib.parse.quote_plus(e)) for e in engines]
            elif isinstance(v, str) and "{task" in v:
                out += [v.format(task=t, task_q=urllib.parse.quote_plus(t)) for t in tasks]
            else:
                out.append(expand(v, engines, tasks))
        return out
    return value


def write(cfg, name, src, rows, meta):
    """`arm` keeps neutral engine searches apart from searches for tasks we chose ourselves."""
    meta = {"source": src.get("source", name), "arm": src.get("arm", "engine"), **meta}
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = ROOT / "data" / "raw" / cfg["phase"] / name / f"{stamp}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        for r in rows:
            f.write(json.dumps({**meta, "payload": json.dumps(r)}) + "\n")


def collect_actor(cfg, budget, name, src):
    budget.reserve(name, src["group"], src["max_usd"])
    run = apify.run_actor(src["actor"], expand(src["input"], cfg["engines"], cfg.get("tasks", ())),
                          src["max_usd"], src.get("timeout_s", 900), src.get("build"))
    rows = apify.items(run["defaultDatasetId"])
    row = budget.settle(name, {"phase": cfg["phase"], "source": src.get("source", name), "job": name, "actor": src["actor"],
                               **apify.summarize(run, len(rows))})
    write(cfg, name, src, rows, {"run_id": run["id"], "collected_at": run["startedAt"]})
    return row


def wildchat_page(src, offset):
    q = urllib.parse.urlencode({"dataset": src["dataset"], "config": "default", "split": "train",
                                "offset": offset, "length": src["page_size"]})
    for attempt in range(6):
        try:
            with urllib.request.urlopen(f"https://datasets-server.huggingface.co/rows?{q}", timeout=60) as r:
                page = json.load(r)["rows"]
            break
        except OSError:
            if attempt == 5:
                raise
            time.sleep(3 * 2 ** attempt)
    out = []
    for x in page:
        row = x["row"]
        first = next((m for m in row["conversation"] if m["role"] == "user"), None)
        if first:  # only what we need: no IP hash, headers or location
            out.append({"id": row["conversation_hash"], "text": first["content"], "model": row["model"],
                        "language": row["language"], "timestamp": str(row["timestamp"])})
    return out


def collect_wildchat(cfg, src):
    """Random pages from Hugging Face's public rows API. Free."""
    t0, rng = time.time(), random.Random(src["seed"])
    offsets = [rng.randrange(src["total_rows"] - 100) for _ in range(src["pages"])]
    with ThreadPoolExecutor(3) as pool:
        rows = [r for page in pool.map(lambda o: wildchat_page(src, o), offsets) for r in page]
    write(cfg, "wildchat", src, rows, {"run_id": None, "collected_at": datetime.now(timezone.utc).isoformat()})
    return {"source": "wildchat", "status": "SUCCEEDED", "items": len(rows),
            "run_secs": round(time.time() - t0, 1), "counted_usd": 0}


def main():
    cfg = json.loads(Path(sys.argv[1]).read_text())
    only = set(sys.argv[2:])
    budget = Budget(ROOT / "data" / "ledger.jsonl", cfg["total_usd"], cfg["group_caps"])
    jobs = {n: s for n, s in cfg["sources"].items() if s.get("enabled", True) and (not only or n in only)}

    if any("actor" in s for s in jobs.values()):
        apify.token()  # fetch once: parallel CLI calls can come back empty

    def one(item):
        name, src = item
        try:
            return collect_wildchat(cfg, src) if name == "wildchat" else collect_actor(cfg, budget, name, src)
        except Exception as e:  # one source failing must not lose the others
            detail = e.read().decode()[:300] if hasattr(e, "read") else ""
            return {"source": name, "status": "ERROR", "error": f"{type(e).__name__}: {e} {detail}"}

    with ThreadPoolExecutor(max(len(jobs), 1)) as pool:
        results = []
        for r in pool.map(one, jobs.items()):
            results.append(r)
            print(json.dumps(r), flush=True)
    print(f"counted spend so far: ${budget.spent():.4f}")
    sys.exit(any(r["status"] != "SUCCEEDED" for r in results))


if __name__ == "__main__":
    main()
