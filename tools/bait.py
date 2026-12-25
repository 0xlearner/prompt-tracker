"""Count captions that ask you to comment a word to be sent something. Plain text rules, no AI labels.

A caption counts only if a quoted or ALL-CAPS word follows "comment"/"type"/"drop", with an offer close by.
"""
import json
import re
from pathlib import Path

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
FILES = {"Instagram": ["full/instagram_*/*.jsonl", "pilot/instagram/*.jsonl"],
         "TikTok": ["tiktok_rerun/*/*.jsonl"], "Facebook": ["full/facebook/*.jsonl", "pilot/facebook/*.jsonl"]}
FIELD = {"Instagram": "caption", "TikTok": "desc", "Facebook": "text"}
SEARCH = {"Instagram": "source", "TikTok": "searchQuery"}
OWNER = {"Instagram": "ownerUsername", "TikTok": "authorUniqueId", "Facebook": "pageName"}
QUOTED = re.compile(r"\b(?:comment|type|drop|write|reply)\b(?:\s+(?:the\s+word|down|below|me|with|the|word|a|just|only))*"
                    r"\s*[:\-–—👉➡️]*\s*[\"“”„«'‘*]+\s*[^\"“”»'’*\n]{1,30}[\"“”»'’*]+", re.I)
CAPS = re.compile(r"\b(?:[Cc]omment|COMMENT|[Tt]ype|[Dd]rop)\s+(?:(?:the word|below|down)\s+)?[:\-]?\s*[A-Z][A-Z0-9]{2,20}\b")
OFFER = re.compile(r"\b(?:i['’]?ll|i will|we['’]?ll|we will|and i|to get|get the|to receive|for the|for full|for prompt|dm you|"
                   r"send you|sent to|in your dm|for link|for access|want (?:the|this)|if you want)", re.I)


def is_bait(text):
    m = QUOTED.search(text) or CAPS.search(text)
    return bool(m and OFFER.search(text[max(0, m.start() - 90):m.end() + 130]))


def count():
    out = []
    for source, globs in FILES.items():
        seen = {}
        for g in globs:
            for f in RAW.glob(g):
                for line in f.open():
                    p = json.loads(json.loads(line)["payload"])
                    text = p.get(FIELD[source]) or ""
                    if len(text.strip()) >= 3:
                        key = " ".join(text.lower().split())
                        kinds = seen[key][2] if key in seen else set()  # a caption can turn up in both kinds of search
                        seen[key] = (text, p.get(OWNER[source]), kinds | {"prompt" in (p.get(SEARCH.get(source)) or "").lower()})
        hits = [o for t, o, _ in seen.values() if is_bait(t)]
        split = {name: [is_bait(t) for t, _, kinds in seen.values() if flag in kinds]
                 for name, flag in (("prompt_search", True), ("other_search", False))}
        out.append({"source_name": source, "posts": len(seen), "bait": len(hits),
                    "accounts": len({o for _, o, _ in seen.values()}), "bait_accounts": len(set(hits)),
                    **({k: [sum(v), len(v)] for k, v in split.items()} if source in SEARCH else {})})
    return out


if __name__ == "__main__":
    print(*count(), sep="\n")
