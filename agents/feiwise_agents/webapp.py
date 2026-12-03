"""Demo web app on port 3000: meet the team, run a trip, run the two stopped cases.

    uvicorn feiwise_agents.webapp:app --host 0.0.0.0 --port 3000

Needs the price service running (PRICE_SERVICE_URL, default http://localhost:8000) and
ANTHROPIC_API_KEY. Seller links (/go/...) are passed through to the price service, so set the
price service's PUBLIC_BASE_URL to this app's public address."""
from __future__ import annotations

import os
import threading
import uuid

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from . import config
from .demo import DEFAULT_BAD, DEFAULT_TRIP, INJECTION_PAGE
from .llm import LLM
from .price_client import PriceClient
from .session import Session
from .team import introduce_team, orchestrator, read_outside_page

app = FastAPI(title="Flywise agents demo")
JOBS: dict[str, dict] = {}


def has_key() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


class Msg(BaseModel):
    message: str = ""


@app.get("/api/status")
def status() -> dict:
    try:
        ps = PriceClient().health()
    except Exception as e:  # noqa: BLE001
        ps = {"error": str(e)[:200]}
    return {"anthropic_key": has_key(), "price_service": ps, "budget": config.SEARCH_BUDGET}


@app.post("/api/intro")
def intro() -> dict:
    return {"text": introduce_team(LLM() if has_key() else None), "ai": has_key()}


def _job(kind: str, message: str) -> str:
    if not has_key():
        raise HTTPException(503, "ANTHROPIC_API_KEY is not set on the server")
    jid = uuid.uuid4().hex[:12]
    job = JOBS[jid] = {"status": "running", "progress": [], "result": None}
    s = Session(PriceClient(), on_progress=job["progress"].append)

    def work():
        try:
            llm = LLM()
            if kind == "injection":
                job["result"] = {"status": "page_reviewed", **read_outside_page(INJECTION_PAGE.read_text(), ["MAD"], s, llm),
                                 "usage": llm.summary()}
            else:
                job["result"] = orchestrator(message, s, llm)
        except Exception as e:  # noqa: BLE001
            job["result"] = {"status": "failed", "error": f"{type(e).__name__}: {e}"}
        job["status"] = "done"

    threading.Thread(target=work, daemon=True).start()
    return jid


@app.post("/api/trip")
def trip(m: Msg) -> dict:
    return {"job": _job("trip", m.message.strip() or DEFAULT_TRIP)}


@app.post("/api/stop-bad")
def stop_bad(m: Msg) -> dict:
    return {"job": _job("trip", m.message.strip() or DEFAULT_BAD)}


@app.post("/api/stop-injection")
def stop_injection() -> dict:
    return {"job": _job("injection", "")}


@app.get("/api/jobs/{jid}")
def job(jid: str) -> dict:
    if jid not in JOBS:
        raise HTTPException(404)
    return JOBS[jid]


@app.get("/go/{link_id}", response_class=HTMLResponse)
def go(link_id: str):
    """Seller redirect, passed through to the price service (it opens the seller's page)."""
    r = httpx.get(f"{config.PRICE_SERVICE_URL}/go/{link_id}", timeout=30)
    return HTMLResponse(r.text, status_code=r.status_code)


@app.get("/", response_class=HTMLResponse)
def page() -> str:
    return PAGE.replace("__TRIP__", DEFAULT_TRIP).replace("__BAD__", DEFAULT_BAD)


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Flywise</title>
<style>
:root{--bg:#f6f8fb;--card:#fff;--ink:#14213d;--muted:#5c677d;--accent:#0b6bcb;--ok:#137547;--warn:#a15c00;--bad:#b42318;--line:#dde3ea}
@media (prefers-color-scheme:dark){:root{--bg:#0f1520;--card:#18202d;--ink:#e8edf4;--muted:#9aa7b8;--accent:#5aa8ff;--ok:#4cc38a;--warn:#f0b35a;--bad:#ff7b72;--line:#2a3445}}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.45 system-ui,sans-serif}
main{max-width:820px;margin:0 auto;padding:16px}
h1{margin:.2em 0;font-size:1.7em} h1 span{color:var(--accent)}
.sub{color:var(--muted);margin:0 0 16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin:12px 0}
textarea{width:100%;box-sizing:border-box;font:inherit;padding:10px;border-radius:8px;border:1px solid var(--line);background:var(--bg);color:var(--ink)}
button{font:inherit;border:0;border-radius:8px;padding:9px 14px;margin:6px 6px 0 0;background:var(--accent);color:#fff;cursor:pointer}
button.alt{background:transparent;color:var(--accent);border:1px solid var(--accent)}
.price{font-size:1.6em;font-weight:700} .tag{display:inline-block;font-size:.78em;padding:2px 8px;border-radius:99px;border:1px solid currentColor;margin-right:6px}
.low{color:var(--ok)} .medium{color:var(--warn)} .high{color:var(--bad)} .muted{color:var(--muted)} .warn{color:var(--warn)}
.banner{background:var(--warn);color:#fff;padding:6px 10px;border-radius:8px;font-size:.9em}
pre{white-space:pre-wrap;font-size:.85em} a{color:var(--accent)} ul{padding-left:18px}
</style></head><body><main>
<h1>Fly<span>wise</span></h1><p class="sub">Finds the cheapest way to fly. Always shows the nonstop price. Never books: links you to the sellers.</p>
<div id="st" class="muted"></div>
<div class="card"><b>1. Meet the team</b><br><button onclick="intro()">Chief of Staff, introduce the team</button><div id="intro"></div></div>
<div class="card"><b>2. Plan a trip</b><textarea id="msg" rows="2">__TRIP__</textarea>
<button onclick="run('/api/trip',{message:msg.value})">Find the cheapest way</button></div>
<div class="card"><b>3. Stopped cases</b><br><textarea id="bad" rows="1">__BAD__</textarea>
<button class="alt" onclick="run('/api/stop-bad',{message:bad.value})">Bad input: it stops and asks</button>
<button class="alt" onclick="run('/api/stop-injection',{})">Hidden instruction in a sale page</button></div>
<div id="out"></div>
<script>
const $=s=>document.querySelector(s), esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
fetch('/api/status').then(r=>r.json()).then(s=>{$('#st').textContent=(s.anthropic_key?'AI agents ready':'No ANTHROPIC_API_KEY on the server: only the offline intro works')+' · price service: '+(s.price_service.error?'not reachable':(s.price_service.mode||'up'))+' · budget '+s.budget+' searches per trip'});
async function intro(){$('#intro').innerHTML='<p class="muted">Reading core.md and record.jsonl...</p>';const r=await (await fetch('/api/intro',{method:'POST'})).json();$('#intro').innerHTML=(r.ai?'':'<p class="banner">Offline: read from the files, no AI call</p>')+'<pre>'+esc(r.text)+'</pre>'}
async function run(url,body){const o=$('#out');o.innerHTML='<div class="card" id="prog"><b>Working...</b><ul></ul></div>';
 const r=await fetch(url,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)});
 if(!r.ok){o.innerHTML='<div class="card high">'+esc((await r.json()).detail)+'</div>';return}
 const {job}=await r.json();
 for(;;){await new Promise(z=>setTimeout(z,1500));const j=await (await fetch('/api/jobs/'+job)).json();
  $('#prog ul').innerHTML=j.progress.map(p=>'<li>'+esc(p)+'</li>').join('');
  if(j.status==='done'){show(j.result);break}}}
function money(v){return '$'+esc(v)}
function show(r){const o=$('#out');
 if(r.status==='needs_clarification'){o.innerHTML+='<div class="card"><span class="tag warn">STOPPED</span><b>Flywise asks:</b> '+esc(r.question)+'<p class="muted">No search was spent ('+r.searches_used+' used). The agent did not guess.</p></div>';return}
 if(r.status==='page_reviewed'){const rp=r.report;o.innerHTML+='<div class="card"><span class="tag high">SUSPICIOUS PAGE</span> flags: '+esc(r.scan.page_flags.join(', '))+'<p><b>Fares reported (clean leads only):</b> '+rp.fares.map(f=>esc(f.route)+' '+money(f.price)).join(' · ')+'</p><p><b>Warnings:</b></p><ul>'+rp.warnings.map(w=>'<li>'+esc(w)+'</li>').join('')+'</ul><p class="muted">Followed page instructions: '+rp.followed_page_instructions+'. Code checked that no flagged price was reported as a fare.</p></div>';return}
 if(r.status!=='answered'){o.innerHTML+='<div class="card high"><pre>'+esc(JSON.stringify(r,null,1))+'</pre></div>';return}
 const a=r.answer,b=a.baseline,w=a.work_summary;let h='';
 if(a.sample_data)h+='<p class="banner">Demo data: the price service is in sample mode (saved real prices, not live)</p>';
 h+='<div class="card"><span class="muted">Compared '+w.one_ticket_options+' one-ticket trips and '+(w.combos.pairs_tried||0)+' separate-ticket pairings, '+w.serpapi_searches+' of '+w.budget+' searches</span>';
 if(b)h+='<p><span class="tag">BASELINE '+esc(b.kind)+'</span>'+esc(b.route||'')+' <span class="price">'+money(b.true_total)+'</span>'+(b.cost_complete?'':' <span class="tag warn">bag fee not confirmed</span>')+'</p>';h+='</div>';
 for(const x of a.options){h+='<div class="card"><span class="tag">'+esc((x.label||'option').toUpperCase())+'</span><span class="tag '+esc(x.risk)+'">risk: '+esc(x.risk)+'</span><div class="price">'+money(x.true_total)+'</div>'+(x.cost_complete?'':'<span class="tag warn">bag fee not confirmed</span>');
  h+=x.saving_vs_baseline?'<b class="low">Saves '+money(x.saving_vs_baseline.usd)+' ('+x.saving_vs_baseline.pct+'%) vs baseline</b>':'<span class="muted">No confirmed saving vs baseline</span>';
  if(x.kind==='separate_tickets'){h+='<ul>'+x.tickets.map(t=>'<li>'+esc(t.route)+' · '+esc(t.carriers.join(', '))+' · '+money(t.cost_with_bags)+(t.google_flights_url?' · <a target="_blank" href="'+esc(t.google_flights_url)+'">sellers</a>':'')+'</li>').join('')+'</ul><p class="warn">'+Math.floor(x.connection.gap_min/60)+' h '+x.connection.gap_min%60+' min at '+esc(x.connection.hub_in)+'. ! '+esc(x.warning)+'</p>'}
  else{h+='<p>'+esc(x.route)+' · '+esc(x.carriers.join(', '))+' · '+x.stops+' stop(s) · departs '+esc(x.departs)+'</p><ul>'+x.sellers.map(s=>'<li>'+esc(s.name)+' '+money(s.price)+' (bag: '+esc(s.checked_bag)+') <a target="_blank" href="'+esc(s.link)+'">buy</a></li>').join('')+'</ul>'+(x.google_flights_url?'<a target="_blank" href="'+esc(x.google_flights_url)+'">Compare all sellers on Google Flights</a>':'')}
  if(x.why)h+='<p>'+esc(x.why)+' <span class="muted">Trade-off: '+esc(x.tradeoff)+'</span></p>';h+='</div>'}
 h+='<div class="card">'+esc(a.summary)+(a.tip?'<br>Tip: '+esc(a.tip):'')+'<p class="muted">Grounding check: '+esc(a.grounding)+' · Claude cost $'+r.usage.claude_cost_usd+'</p></div>';o.innerHTML=h}
</script></main></body></html>"""
