"use strict";
const $ = s => document.querySelector(s);
const esc = v => String(v ?? "—").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const pct = n => n == null ? "—" : (n*100).toFixed(1)+"%";
const ms = n => n == null ? "—" : Math.round(n)+" ms";
const money = n => n == null ? "—" : "$"+n.toFixed(6);
const date = s => new Date(s).toLocaleString();
const names = {overview:"Overview",runs:"Evaluation runs",traces:"Trace explorer",datasets:"Datasets",compare:"Compare runs"};
let key="", page="overview", runs=[], datasets=[], config={}, traceRun="", tracePage=0, renderEpoch=0;
const notice = text => $("#notice").textContent=text;
async function api(path,options={}){
  const res=await fetch("/api/"+path,{...options,headers:{"Content-Type":"application/json",...(key?{"X-API-Key":key}:{}),...options.headers}});
  if(!res.ok){const err=await res.json().catch(()=>({}));throw Error(typeof err.detail==="string"?err.detail:JSON.stringify(err.detail||"Request failed"))}
  return res.json();
}
const post=(path,data)=>api(path,{method:"POST",body:JSON.stringify(data)});
function heading(title,desc,action=""){return '<section class="page-heading"><div><h1>'+esc(title)+'</h1><p>'+esc(desc)+'</p></div>'+action+'</section>'}
function stat(name,num,detail){return '<div class="stat"><div class="name">'+esc(name)+'</div><div class="num">'+esc(num)+'</div><small>'+esc(detail)+'</small></div>'}
function pill(text,kind=""){return '<span class="pill '+kind+'">'+esc(text)+'</span>'}
function table(headers,rows){return '<div class="table-wrap"><table><thead><tr>'+headers.map(h=>'<th>'+esc(h)+'</th>').join("")+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(c=>'<td>'+c+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>'}
function panel(title,sub,body){return '<section class="panel"><h2>'+esc(title)+'</h2><div class="sub">'+esc(sub)+'</div>'+body+'</section>'}
function bar(label,val,alt=false){return '<div class="bar-row"><span>'+esc(label)+'</span><div class="track"><div class="fill '+(alt?"alt":"")+'" style="width:'+Math.max(0,Math.min(100,(val||0)*100))+'%"></div></div><b>'+pct(val)+'</b></div>'}
function btn(label,action,id=""){return '<button class="link" data-action="'+action+'" data-id="'+esc(id)+'">'+esc(label)+'</button>'}
function runTable(items){return items.length?table(["Run","Model","Pass rate","Quality","P95 latency","Regression"],items.map(r=>[btn(r.name,"run",r.id)+'<small>'+esc(date(r.created_at))+'</small>',esc(r.model),pct(r.summary.pass_rate),pct(r.summary.mean_quality),ms(r.summary.p95_latency_ms),r.comparison?pill(r.comparison.gate_passed?"Passed":"Failed",r.comparison.gate_passed?"ok":"bad"):pill("No baseline")])):'<div class="empty">No evaluation runs yet.</div>'}
function opt(id,label,selected){return '<option value="'+esc(id)+'" '+(id===selected?"selected":"")+'>'+esc(label)+'</option>'}
function field(label,html,hint=""){return '<div class="field"><label>'+label+'</label>'+html+(hint?'<small>'+esc(hint)+'</small>':'')+'</div>'}
function dialog(title,body){$("#modal-title").textContent=title;$("#modal-content").innerHTML=body;if(!$("#modal").open)$("#modal").showModal()}
function hide(){if($("#modal").open)$("#modal").close()}
async function load(){[config,runs,datasets]=await Promise.all([api("config"),api("runs"),api("datasets")])}
async function navigate(p){page=p;document.querySelectorAll(".nav").forEach(n=>n.classList.toggle("active",n.dataset.page===p));$("#crumb").textContent=names[p];await render()}
async function render(){const epoch=++renderEpoch;notice("");try{
  await load();if(epoch!==renderEpoch)return;
  let html="";
  if(page==="overview"){
    const obs=await api("observability");if(epoch!==renderEpoch)return;const s=obs.summary, latest=runs[0];
    html=heading("Evaluation overview","Track quality, latency and regressions across LLM experiments.",pill("Fixture demo available"))+
    '<div class="stats">'+stat("Latest run pass rate",pct(latest?.summary.pass_rate),latest?.name||"No runs")+stat("Recent traces",s.count,obs.window)+stat("P95 latency",ms(s.p95_latency_ms),"Includes synthetic fixture latency")+stat("Known cost",money(s.total_cost_usd),s.known_cost_count+" of "+s.count+" traces priced")+'</div>'+
    '<div class="split">'+panel("Model quality","Mean lexical quality across scored traces",obs.by_model.map((m,i)=>bar(m.model,m.summary.mean_quality,i%2===1)).join("")||'<div class="empty">No traces</div>')+panel("Latest regression","Candidate compared against its saved baseline",latest?.comparison?'<div class="flex">'+pill(latest.comparison.gate_passed?"Gate passed":"Gate failed",latest.comparison.gate_passed?"ok":"bad")+'<b>'+signed(latest.comparison.delta.pass_rate,100," pp")+'</b></div><p class="muted">Pass-rate change · maximum allowed drop '+pct(latest.comparison.max_pass_drop)+'</p>'+bar("Candidate",latest.summary.pass_rate)+bar("Baseline",runs.find(r=>r.id===latest.baseline_id)?.summary.pass_rate,true):'<div class="empty">Run a comparison to see a regression gate.</div>')+'</div>'+
    panel("Recent evaluation runs","Select a run to inspect its individual cases.",runTable(runs.slice(0,6)))+'<p class="hint">Fixture outputs and timings are synthetic; lexical scores are not verified factual accuracy or hallucination detection.</p>';
  } else if(page==="runs"){
    html=heading("Evaluation runs","Inspect reproducible experiments and their regression checks.")+panel("Run history","Most recent 100 runs",runTable(runs));
  } else if(page==="traces"){
    const traces=await api("traces?limit=25&offset="+tracePage*25+(traceRun?"&run_id="+encodeURIComponent(traceRun):""));if(epoch!==renderEpoch)return;
    html=heading("Trace explorer","Inspect model outputs, evaluation scores, token usage and errors.")+'<section class="panel"><div class="control-row">'+field("Filter by run",'<select id="trace-filter">'+opt("","All traces",traceRun)+runs.map(r=>opt(r.id,r.name,traceRun)).join("")+'</select>')+'</div>'+
    (traces.length?table(["Trace / case","Model","Status","Quality","Latency","Tokens","Cost"],traces.map(t=>[btn(t.case_id||t.question.slice(0,35),"trace",t.id)+'<small>'+esc(t.id.slice(0,8))+'</small>',esc(t.model),pill(t.status==="ok"?(t.scores?(t.scores.passed?"Pass":"Fail"):"OK"):"Error",t.status==="ok"&&(!t.scores||t.scores.passed)?"ok":"bad"),pct(t.scores?.quality),ms(t.latency_ms),t.input_tokens==null||t.output_tokens==null?"—":t.input_tokens+t.output_tokens,money(t.cost_usd)])):'<div class="empty">No traces in this view.</div>')+
    '<div class="flex" style="margin-top:15px"><button class="secondary" data-action="prev" '+(tracePage===0?"disabled":"")+'>Previous</button><span class="muted">Page '+(tracePage+1)+'</span><button class="secondary" data-action="next" '+(traces.length<25?"disabled":"")+'>Next</button></div></section>';
  } else if(page==="datasets"){
    html=heading("Datasets","Versioned benchmark cases with references, context and expected terms.",'<button class="secondary" data-action="import">Import JSON</button>')+'<div class="grid-list">'+datasets.map(d=>'<section class="panel dataset-card">'+pill(d.id==="support-v1"?"Bundled":"Custom")+'<h2 style="margin-top:12px">'+esc(d.name)+'</h2><p>'+esc(d.description)+'</p><div class="flex"><b>'+d.case_count+' cases</b><button class="secondary" data-action="dataset" data-id="'+esc(d.id)+'">Inspect</button></div></section>').join("")+'</div>';
  } else if(page==="compare"){
    html=heading("Compare runs","Evaluate pass-rate changes, quality, tail latency and estimated cost.")+'<section class="panel"><form id="compare-form"><div class="control-row">'+field("Baseline",'<select name="baseline" required>'+runs.map(r=>opt(r.id,r.name,runs[1]?.id)).join("")+'</select>')+field("Candidate",'<select name="candidate" required>'+runs.map(r=>opt(r.id,r.name,runs[0]?.id)).join("")+'</select>')+field("Maximum pass-rate drop",'<input name="drop" type="number" min="0" max="1" step=".01" value=".05" required>')+'<button class="primary" type="submit">Compare</button></div></form><div id="comparison-result" class="hint">Choose two compatible runs using the same dataset and threshold.</div></section>';
  }
  $("#view").innerHTML=html;
  $("#trace-filter")?.addEventListener("change",e=>{traceRun=e.target.value;tracePage=0;render()});
  $("#compare-form")?.addEventListener("submit",async e=>{e.preventDefault();const f=new FormData(e.target);try{const result=await api("compare?"+new URLSearchParams({baseline_id:f.get("baseline"),candidate_id:f.get("candidate"),max_pass_drop:f.get("drop")}));$("#comparison-result").innerHTML=comparisonHTML(result)}catch(err){notice(err.message)}});
}catch(e){notice(e.message);$("#view").innerHTML='<div class="empty">Could not load workspace. If authentication is enabled, set the API key.</div>'}}
function signed(v,m=1,suffix="",digits=2){return v==null?"—":(v>=0?"+":"")+(v*m).toFixed(digits)+suffix}
function comparisonHTML(c){return '<div class="flex">'+pill(c.gate_passed?"Regression gate passed":"Regression gate failed",c.gate_passed?"ok":"bad")+'<span>Allowed pass-rate drop: '+pct(c.max_pass_drop)+'</span></div>'+table(["Metric","Candidate − baseline"],[["Pass rate",signed(c.delta.pass_rate,100," pp")],["Mean quality",signed(c.delta.mean_quality,100," pp")],["P95 latency",signed(c.delta.p95_latency_ms,1," ms")],["Total cost",c.delta.total_cost_usd==null?"—":signed(c.delta.total_cost_usd,1," USD",6)]])}
function newRun(){dialog("New evaluation",'<form id="run-form">'+field("Run name",'<input name="name" required maxlength="120" value="Support experiment">')+field("Dataset",'<select name="dataset_id">'+datasets.map(d=>opt(d.id,d.name,"support-v1")).join("")+'</select>')+field("Provider",'<select name="provider">'+(config.providers||[]).map(p=>opt(p,p,"fixture-candidate")).join("")+'</select>','Fixtures replay fixed outputs and ignore prompt changes. Live provider requires server credentials.')+field("Baseline (optional)",'<select name="baseline_id">'+opt("","No baseline","")+runs.map(r=>opt(r.id,r.name,"")).join("")+'</select>')+field("Pass threshold (0–1)",'<input type="number" name="pass_threshold" value=".65" step=".01" min="0" max="1" required>')+field("Maximum pass-rate drop",'<input type="number" name="max_pass_drop" value=".05" step=".01" min="0" max="1" required>')+field("System prompt",'<textarea name="system_prompt" maxlength="4000">Answer the question using the provided context. Be concise.</textarea>')+'<button class="primary" type="submit">Start evaluation</button><p id="run-error" role="status" class="hint"></p></form>');
$("#run-form").addEventListener("submit",async e=>{e.preventDefault();const b=e.target.querySelector("button[type=submit]");b.disabled=true;b.textContent="Running…";const f=Object.fromEntries(new FormData(e.target));f.baseline_id=f.baseline_id||null;f.pass_threshold=Number(f.pass_threshold);f.max_pass_drop=Number(f.max_pass_drop);try{const r=await post("runs",f);hide();await navigate("runs");await inspectRun(r.id)}catch(err){$("#run-error").textContent=err.message;b.disabled=false;b.textContent="Start evaluation"}});
}
async function inspectRun(id){const r=await api("runs/"+encodeURIComponent(id));const s=r.summary;dialog(r.name,'<p class="hint">'+esc(r.model)+" · "+esc(r.dataset_name)+" · "+esc(date(r.created_at))+'</p><div class="metric-grid">'+[["Pass rate",pct(s.pass_rate)],["Quality",pct(s.mean_quality)],["P95 latency",ms(s.p95_latency_ms)],["Success rate",pct(s.success_rate)],["Exact match",pct(s.exact_match)],["Cost",money(s.total_cost_usd)]].map(([k,v])=>'<div><span class="label">'+esc(k)+'</span><b>'+esc(v)+'</b></div>').join("")+'</div><p class="label">System prompt</p><div class="detail">'+esc(r.system_prompt)+'</div>'+(r.comparison?comparisonHTML(r.comparison):"")+'<button class="primary" data-action="view-traces" data-id="'+esc(r.id)+'">Inspect '+s.count+' traces</button>')}
async function inspectTrace(id){const t=await api("traces/"+encodeURIComponent(id));dialog("Trace "+t.id.slice(0,8),'<div class="flex">'+pill(t.status,t.status==="ok"?"ok":"bad")+'<span class="muted">'+esc(t.model)+" · "+esc(t.usage_source)+'</span></div>'+[["Question",t.question],["Context",t.context],["Reference",t.reference],["Response",t.response],["Error",t.error]].filter(([,v])=>v!=null).map(([k,v])=>'<p class="label">'+k+'</p><div class="detail">'+esc(v)+'</div>').join("")+'<div class="metric-grid">'+[["Quality",pct(t.scores?.quality)],["Token F1",pct(t.scores?.token_f1)],["Context overlap",pct(t.scores?.context_overlap)],["Required terms",pct(t.scores?.keyword_coverage)],["Latency",ms(t.latency_ms)],["Cost",money(t.cost_usd)]].map(([k,v])=>'<div><span class="label">'+k+'</span><b>'+esc(v)+'</b></div>').join("")+'</div>')}
document.addEventListener("click",async e=>{const b=e.target.closest("[data-action]");if(!b)return;const {action,id}=b.dataset;try{
if(action==="run")await inspectRun(id);
if(action==="trace")await inspectTrace(id);
if(action==="view-traces"){hide();traceRun=id;tracePage=0;await navigate("traces")}
if(action==="prev"){tracePage=Math.max(0,tracePage-1);await render()}
if(action==="next"){tracePage++;await render()}
if(action==="dataset"){const d=await api("datasets/"+encodeURIComponent(id));dialog(d.name,'<p class="hint">'+esc(d.description)+'</p>'+d.cases.map(c=>'<p class="label">'+esc(c.id)+" · "+esc(c.category)+'</p><div class="detail">'+esc(c.question)+"\nReference: "+esc(c.reference)+"\nContext: "+esc(c.context)+"\nRequired: "+esc(c.required.join(", "))+'</div>').join(""))}
if(action==="import"){dialog("Import dataset",'<form id="import-form">'+field("Dataset JSON",'<textarea name="json" required rows="10" placeholder=\'{"name":"My benchmark","cases":[{"id":"q1","question":"1+1?","reference":"2"}]}\'></textarea>','Use the dataset schema shown in the API reference. Custom datasets need a live provider.')+'<button class="primary">Import</button><p id="import-error" class="hint" role="status"></p></form>');$("#import-form").addEventListener("submit",async ev=>{ev.preventDefault();try{await post("datasets",JSON.parse(new FormData(ev.target).get("json")));hide();await render()}catch(err){$("#import-error").textContent=err.message}})}
}catch(err){notice(err.message)}});
document.querySelectorAll(".nav").forEach(n=>n.addEventListener("click",()=>navigate(n.dataset.page)));
$("#close").addEventListener("click",hide);
$("#new-run").addEventListener("click",async()=>{try{await load();newRun()}catch(e){notice(e.message)}});
$("#auth").addEventListener("click",()=>{dialog("Workspace API key",'<form id="key-form">'+field("API key",'<input name="key" type="password" autocomplete="off">','Stored only in page memory. Leave empty for the local demo.')+'<button class="primary">Apply</button></form>');$("#key-form").addEventListener("submit",e=>{e.preventDefault();key=new FormData(e.target).get("key");hide();render()})});
render();
