"""Compare blind second-reader labels (data/blind.txt) with the model's labels."""
import collections
import json
import subprocess
from pathlib import Path

D = Path(__file__).resolve().parents[1] / "data"
S = dict(F="full_prompt", P="prompt_promo", U="use_case", H="help_request", D="discussion", N="not_ai")
O = dict(t="text", i="image", v="video", c="code", a="audio", u="unclear")
C = dict(ec="ecommerce_product", mk="marketing_social", bp="business_productivity", cj="career_jobs", cd="coding_data",
         ws="writing_storytelling", tl="translation_language", ed="education_research", pp="portrait_photo_edit",
         ad="art_design", vc="video_creation", rp="roleplay_companionship", hw="health_wellness", pl="personal_life",
         fi="finance_investing", pi="prompting_itself", gq="general_question", un="unclear")
ids = json.loads((D / "blind_ids.json").read_text())
mine = [x.split() for x in (D / "blind.txt").read_text().replace("\n", "").split(";")]
assert [int(m[0]) for m in mine] == list(range(len(ids)))
q = "SELECT text_id, source, signal, output_type, category FROM workspace.prompt_tracker.labels WHERE text_id IN (%s)"
r = subprocess.run(["databricks", "experimental", "aitools", "tools", "query", q % ",".join(f"'{i}'" for i in ids),
                    "--profile", "prompt-tracker", "-o", "json"], capture_output=True, text=True, check=True)
model = {x["text_id"]: x for x in json.loads(r.stdout)}
hit, tot, miss, vis = collections.Counter(), collections.Counter(), collections.Counter(), collections.defaultdict(list)
for i, (_, s, o, c) in zip(ids, mine):
    m = model[i]
    src = m["source"]
    asks = m["signal"] not in ("not_ai", "discussion")
    pairs = [("output", O[o], m["output_type"]), ("category", C[c], m["category"]),
             ("visual", o in "iv", m["output_type"] in ("image", "video"))]
    if s != "-":
        pairs += [("signal", S[s], m["signal"]), ("asks_ai", s not in "DN", asks)]
    for k, a, b in pairs:
        for key in (k, (k, src)):
            tot[key] += 1
            hit[key] += a == b
        if a != b and k in ("category", "signal"):
            miss[(k, a, b)] += 1
    vis[src].append((o in "iv", m["output_type"] in ("image", "video")))
for k in ("signal", "asks_ai", "output", "visual", "category"):
    print(k, f"{hit[k]}/{tot[k]} = {hit[k]/tot[k]:.0%}", {s[1]: f"{hit[s]}/{tot[s]}" for s in tot if isinstance(s, tuple) and s[0] == k})
print("visual count, reader vs model:", {s: (sum(a for a, _ in v), sum(b for _, b in v), len(v)) for s, v in vis.items()})
print("most common disagreements (reader, model):", miss.most_common(16))
