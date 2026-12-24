"""Build data/label.html, an offline page for blind hand-labelling: 50 texts per source, model labels hidden."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SQL = """SELECT text_id, source, left(text, 1500) AS text FROM (
  SELECT s.*, row_number() OVER (PARTITION BY s.source ORDER BY md5(concat(s.text_id, 'hand'))) AS rn
  FROM workspace.prompt_tracker.silver_items s JOIN workspace.prompt_tracker.labels l USING (text_id)
  WHERE is_template_rep) WHERE rn <= 50 ORDER BY md5(text_id)"""
FIELDS = {
    "signal": ["full_prompt", "prompt_promo", "use_case", "help_request", "discussion", "not_ai"],
    "output_type": ["text", "image", "video", "code", "audio", "unclear"],
    "category": ["ecommerce_product", "marketing_social", "business_productivity", "career_jobs", "coding_data",
                 "writing_storytelling", "translation_language", "education_research", "portrait_photo_edit",
                 "art_design", "video_creation", "roleplay_companionship", "health_wellness", "personal_life",
                 "finance_investing", "prompting_itself", "general_question", "unclear"]}
PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width"><title>Label prompts</title>
<style>:root{color-scheme:light dark}body{font:16px/1.5 system-ui;max-width:860px;margin:24px auto;padding:0 16px}
#t{white-space:pre-wrap;overflow-wrap:anywhere;border:1px solid #8886;border-radius:8px;padding:14px;max-height:38vh;overflow:auto}
button{font:inherit;margin:3px;padding:5px 11px;border:1px solid #8888;border-radius:7px;background:none;color:inherit;cursor:pointer}
button.on{background:#2563eb;color:#fff}h3{margin:14px 0 4px;font-size:14px}</style>
<p><b id=n></b> <span id=s></span></p><div id=t></div><div id=f></div>
<p><button id=b>Back</button><button id=k>Next</button><button id=d>Download labels</button></p>
<script>const D=__DATA__,F=__FIELDS__,K='prompt-labels';let L=JSON.parse(localStorage[K]||'{}');
const need=x=>Object.keys(F).filter(f=>f!='signal'||!['google','wildchat'].includes(x.source));
const ok=x=>need(x).every(f=>(L[x.text_id]||{})[f]);let i=Math.max(0,D.findIndex(x=>!ok(x)));const $=x=>document.getElementById(x);
function draw(){const x=D[i];$('n').textContent=`${i+1} / ${D.length} (${D.filter(ok).length} done)`;$('s').textContent='from '+x.source;$('t').textContent=x.text;$('f').textContent='';
for(const f of need(x)){const h=document.createElement('h3');h.textContent=f.replace('_',' ');$('f').append(h);for(const v of F[f]){const b=document.createElement('button');b.textContent=v.replaceAll('_',' ');b.className=(L[x.text_id]||{})[f]==v?'on':'';
b.onclick=()=>{(L[x.text_id]??={})[f]=v;localStorage[K]=JSON.stringify(L);draw()};$('f').append(b)}}}
$('b').onclick=()=>{i=Math.max(0,i-1);draw()};$('k').onclick=()=>{i=Math.min(D.length-1,i+1);draw()};
$('d').onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(L)]));a.download='hand_labels.json';a.click()};draw()</script>"""

r = subprocess.run(["databricks", "experimental", "aitools", "tools", "query", SQL, "--profile", "prompt-tracker",
                    "-o", "json"], capture_output=True, text=True, check=True)
rows = json.loads(r.stdout)
data = json.dumps(rows, ensure_ascii=False).replace("<", "\\u003c")  # scraped text must not become markup
(ROOT / "data" / "label.html").write_text(PAGE.replace("__FIELDS__", json.dumps(FIELDS)).replace("__DATA__", data))
print(len(rows), "texts")
