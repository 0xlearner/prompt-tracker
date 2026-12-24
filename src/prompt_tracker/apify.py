"""Minimal Apify API client (standard library only)."""
import functools
import json
import os
import subprocess
import time
import urllib.parse
import urllib.request

API = "https://api.apify.com/v2"
DONE = {"SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"}


@functools.cache
def token():
    """APIFY_TOKEN in CI; the logged-in Apify CLI on a developer machine."""
    if os.environ.get("APIFY_TOKEN"):
        return os.environ["APIFY_TOKEN"]
    out = subprocess.run(["apify", "auth", "token"], capture_output=True, text=True, timeout=30).stdout.split()
    if not out or not out[-1].startswith("apify_api_"):
        raise RuntimeError("No Apify token: set APIFY_TOKEN or run `apify login`")
    return out[-1]


def call(method, path, body=None, **params):
    url = f"{API}/{path}" + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(
        url, method=method, data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {token()}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def run_actor(actor, run_input, max_usd, timeout_s, build=None):
    run = call("POST", f"acts/{actor.replace('/', '~')}/runs", run_input,
               maxTotalChargeUsd=max_usd, timeout=timeout_s, **({"build": build} if build else {}))["data"]
    while run["status"] not in DONE:
        run = call("GET", f"actor-runs/{run['id']}", waitForFinish=60)["data"]
    time.sleep(8)  # usage figures settle shortly after the run ends
    return call("GET", f"actor-runs/{run['id']}")["data"]


def items(dataset_id):
    out, offset = [], 0
    while True:
        page = call("GET", f"datasets/{dataset_id}/items", offset=offset, limit=1000)
        out += page
        if len(page) < 1000:
            return out
        offset += 1000


def event_prices(run):
    events = ((run.get("pricingInfo") or {}).get("pricingPerEvent") or {}).get("actorChargeEvents") or {}
    prices = {}
    for name, e in events.items():
        tiers = e.get("eventTieredPricingUsd") or {}
        free = (tiers.get("FREE") or {}).get("tieredEventPriceUsd")
        prices[name] = e.get("eventPriceUsd") or free or 0
    return prices


def summarize(run, n_items):
    prices, counts = event_prices(run), run.get("chargedEventCounts") or {}
    secs = (run.get("stats") or {}).get("runTimeSecs") or 0
    return {
        "run_id": run["id"], "status": run["status"], "started_at": run["startedAt"],
        "items": n_items, "run_secs": secs,
        "items_per_min": round(n_items / secs * 60, 1) if secs else None,
        "events": counts,
        "list_price_usd": round(sum(prices.get(k, 0) * v for k, v in counts.items()), 6),
        "usage_usd": round(run.get("usageTotalUsd") or 0, 6),
    }
