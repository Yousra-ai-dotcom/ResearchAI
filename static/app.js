"use strict";
const $ = (s,root=document) => root.querySelector(s);
const $$ = (s,root=document) => [...root.querySelectorAll(s)];
const create = (tag,content,cls) => {
  const n=document.createElement(tag);
  if(content!==undefined && content!==null)n.textContent=content;
  if(cls)n.className=cls;
  return n;
};
const state={view:"workspace",job:null,events:[],health:null,stream:null,poll:null,token:0,tab:"report",historySequence:0,documents:[],preview:null};
const modeLabels={demo:"Démo locale",live:"Recherche web",documents:"Documents locaux",hybrid:"Recherche hybride"};
const names={planner:"Planner",researcher:"Researcher",verifier:"Verifier",writer:"Writer",quality:"Contrôle",system:"Système"};
const stages=[["planner","▤"],["researcher","⌕"],["verifier","✓"],["writer","≡"]];
const terminal=new Set(["completed","failed","cancelled"]);
const label={queued:"En attente",running:"En cours",completed:"Terminée",failed:"Échec",cancelled:"Annulée"};
const fmtDate=v=>{try{return new Date(v).toLocaleString("fr-FR",{dateStyle:"medium",timeStyle:"short"});}catch{return "—";}};
const fmtTime=v=>new Date(v).toLocaleTimeString("fr-FR");
const dur=ms=>ms===0?"<1 ms":ms<1000?ms+" ms":(ms/1000).toFixed(1)+" s";
async function api(path,options={}){
  const response=await fetch("/api"+path,{...options,headers:{"Content-Type":"application/json",...(options.headers||{})}});
  if(response.status===204)return null;
  const body=await response.json().catch(()=>({}));
  if(!response.ok)throw Error(typeof body.detail==="string"?body.detail:"Une erreur est survenue ("+response.status+").");
  return body;
}
function notify(text="",error=false){
  const el=$("#notification");el.hidden=!text;el.textContent=text;el.classList.toggle("error-box",error);
  if(text)el.scrollIntoView({block:"nearest",behavior:"smooth"});
}
function button(text,fn,cls="small-btn"){
  const b=create("button",text,cls);b.type="button";b.addEventListener("click",fn);return b;
}
function stopMonitoring(){
  if(state.stream){state.stream.close();state.stream=null;}
  if(state.poll){clearTimeout(state.poll);state.poll=null;}
}
function setView(view){
  if(state.view!==view)notify();
  state.view=view;
  $$(".view").forEach(n=>n.hidden=n.id!==view+"-view");
  $$(".nav").forEach(n=>{n.classList.toggle("active",n.dataset.view===view);n.setAttribute("aria-current",n.dataset.view===view?"page":"false");});
  $("#breadcrumbs").textContent="Workspace / "+({workspace:"Recherche",documents:"Bibliothèque",history:"Historique",insights:"Statistiques",settings:"Configuration"}[view]);
  $("#sidebar").classList.remove("open");$("#menu-btn").setAttribute("aria-expanded","false");
  if(view==="documents")loadDocuments();
  if(view==="history")loadHistory();
  if(view==="insights")loadStats();
  if(view==="settings")renderSettings();
}
function home(){
  ++state.token;stopMonitoring();state.job=null;state.events=[];
  $("#home-panel").hidden=false;$("#job-panel").hidden=true;setView("workspace");
  $$(".recent-item").forEach(n=>n.classList.remove("active"));window.scrollTo({top:0,behavior:"smooth"});
}
async function refreshHealth(){
  try{
    state.health=await api("/health");
    const s=$("#server-status");s.replaceChildren(create("span",null,"status-dot"),document.createTextNode(state.health.live_configured?"Live configuré":"Démo disponible"));
    s.classList.remove("offline");
    $("#mode").querySelector('[value="live"]').disabled=!state.health.live_configured;
    $("#mode").querySelector('[value="hybrid"]').disabled=!state.health.live_configured;
    $("#document-answer").querySelector('[value="llm"]').disabled=!state.health.model;
    $("#embedding-label").textContent="Ollama · "+state.health.embedding_model;
    loadDocuments();
    if(!state.health.live_configured && ["live","hybrid"].includes($("#mode").value))$("#mode").value="demo";
    renderSettings();updateMode();
  }catch(e){
    const s=$("#server-status");s.replaceChildren(create("span",null,"status-dot"),document.createTextNode("Serveur indisponible"));s.classList.add("offline");
  }
}
function updateMode(){
  const mode=$("#mode").value,local=["documents","hybrid"].includes(mode);
  $("#mode-tag").textContent=modeLabels[mode];
  $("#doc-options").hidden=!local;$("#answer-option").hidden=mode!=="documents";$("#focus").disabled=mode==="documents";
  $("#mode-note").textContent=({demo:"Corpus local limité sur l'IA, sans appels externes.",live:"Les requêtes sont transmises à Tavily ; rédaction via Ollama.",documents:"Recherche locale : aucune requête web. La synthèse optionnelle utilise Ollama.",hybrid:"Tavily reçoit uniquement les requêtes dérivées de ta question. Les passages locaux sont traités par Ollama."})[mode];
}
function setQuestionCounter(){
  $("#counter").textContent=$("#question").value.length+" / 600";
}
$("#question").addEventListener("input",setQuestionCounter);
$("#mode").addEventListener("change",updateMode);
$$("[data-example]").forEach(btn=>btn.addEventListener("click",()=>{$("#question").value=btn.dataset.example;setQuestionCounter();$("#question").focus();}));
$$("[data-view]").forEach(btn=>btn.addEventListener("click",()=>setView(btn.dataset.view)));
$("#new-research").addEventListener("click",home);$("#back-home").addEventListener("click",home);$("#history-new").addEventListener("click",home);
$("#menu-btn").addEventListener("click",()=>{const open=$("#sidebar").classList.toggle("open");$("#menu-btn").setAttribute("aria-expanded",String(open));});
document.addEventListener("keydown",e=>{if(e.key==="Escape"){$("#sidebar").classList.remove("open");$("#menu-btn").setAttribute("aria-expanded","false");}});
let theme="light";
try{theme=localStorage.getItem("researchai-theme")||"light";}catch{}
function applyTheme(){document.documentElement.dataset.theme=theme;$("#theme-btn").setAttribute("aria-pressed",String(theme==="dark"));}
applyTheme();
$("#theme-btn").addEventListener("click",()=>{theme=theme==="light"?"dark":"light";applyTheme();try{localStorage.setItem("researchai-theme",theme);}catch{}});
$("#research-form").addEventListener("submit",async e=>{
  e.preventDefault();const submit=$("#submit-btn");submit.disabled=true;notify();
  const question=$("#question").value.trim();
  if(question.length<10){notify("La question doit comporter au moins 10 caractères.",true);submit.disabled=false;return;}
  try{
    const job=await api("/research",{method:"POST",body:JSON.stringify({question,mode:$("#mode").value,
      language:$("#language").value,focus:$("#focus").value,document_ids:$$('#doc-selection input:checked').map(n=>n.value),retrieval:$("#retrieval").value,document_answer:$("#document-answer").value,depth:$('input[name="depth"]:checked').value})});
    await openJob(job.id);
  }catch(err){notify(err.message,true);}finally{submit.disabled=false;}
});
async function loadRecent(){
  try{
    const [history,stats]=await Promise.all([api("/research?limit=8"),api("/stats")]);
    $("#nav-count").textContent=stats.total;
    const list=$("#recent-list");list.replaceChildren();
    if(!history.items.length){list.append(create("p","Aucune recherche"));return;}
    history.items.forEach(job=>{
      const b=button((job.pinned?"★ ":"")+job.question,()=>openJob(job.id),"recent-item");b.title=job.question;
      b.classList.toggle("active",state.job?.id===job.id);list.append(b);
    });
  }catch{}
}
function selectTab(tab){
  state.tab=tab;
  $$("[data-tab]").forEach(b=>{const active=b.dataset.tab===tab;b.classList.toggle("active",active);b.setAttribute("aria-selected",String(active));});
  for(const t of ["report","sources","trace"])$("#"+t+"-pane").hidden=t!==tab;
}
$$("[data-tab]").forEach(b=>b.addEventListener("click",()=>selectTab(b.dataset.tab)));
async function openJob(id){
  const token=++state.token;stopMonitoring();notify();
  try{
    const [job,data]=await Promise.all([api("/research/"+id),api("/research/"+id+"/events")]);
    if(token!==state.token)return;
    state.job=job;state.events=data.events;
    $("#home-panel").hidden=true;$("#job-panel").hidden=false;
    setView("workspace");selectTab("report");renderJob();loadRecent();
    if(!terminal.has(job.status))monitor(id,token);
    window.scrollTo({top:0,behavior:"smooth"});
  }catch(e){if(token===state.token)notify(e.message,true);}
}
function addStage(event){
  if(!state.events.some(e=>e.id===event.id))state.events.push(event);
  state.events.sort((a,b)=>a.id-b.id);
  if(state.job && !terminal.has(state.job.status))state.job.status="running";
  renderProgress();renderTrace();renderJobHeader();
}
function monitor(id,token){
  if(token!==state.token)return;
  const cursor=state.events.at(-1)?.id||0;
  if(typeof EventSource==="undefined"){poll(id,token);return;}
  const stream=new EventSource("/api/research/"+id+"/stream?after="+cursor);state.stream=stream;
  stream.addEventListener("stage",e=>{if(token===state.token){try{addStage(JSON.parse(e.data));}catch{}}});
  stream.addEventListener("terminal",async()=>{stream.close();if(token===state.token){state.stream=null;await refreshJob(id,token);}});
  stream.onerror=()=>{stream.close();if(token===state.token){state.stream=null;poll(id,token);}};
}
async function refreshJob(id,token){
  const cursor=state.events.at(-1)?.id||0;
  try{
    const [job,data]=await Promise.all([api("/research/"+id),api("/research/"+id+"/events?after="+cursor)]);
    if(token!==state.token)return true;
    data.events.forEach(e=>{if(!state.events.some(old=>old.id===e.id))state.events.push(e);});
    state.job=job;renderJob();
    if(terminal.has(job.status)){loadRecent();if(state.view==="history")loadHistory();if(state.view==="insights")loadStats();return true;}
    return false;
  }catch(e){if(token===state.token)notify(e.message,true);return true;}
}
async function poll(id,token){
  if(token!==state.token)return;
  if(!await refreshJob(id,token) && token===state.token)state.poll=setTimeout(()=>poll(id,token),1000);
}
function renderJobHeader(){
  const job=state.job;if(!job)return;
  $("#job-title").textContent=job.report?.title||job.question;
  $("#job-mode").textContent=modeLabels[job.request.mode]||job.request.mode;
  $("#job-state").textContent=label[job.status]||job.status;
  $("#job-date").textContent=fmtDate(job.created_at);
  $("#cancel-btn").hidden=terminal.has(job.status);
  $("#cancel-btn").disabled=job.cancel_requested||false;
  $("#cancel-btn").textContent=job.cancel_requested?"Annulation en cours…":"Annuler";
  $("#pin-btn").hidden=!terminal.has(job.status);
  $("#pin-btn").textContent=job.pinned?"★ Épinglée":"☆ Épingler";
  const err=$("#job-error");err.hidden=!(job.error||job.status==="cancelled");err.textContent=job.error||"Recherche annulée.";
}
function renderProgress(){
  const grid=$("#agent-grid");grid.replaceChildren();
  let completed=0;
  stages.forEach(([key,icon])=>{
    const items=state.events.filter(e=>e.stage===key);
    const last=items.filter(e=>e.status!=="info").at(-1);
    const isDone=last?.status==="completed";if(isDone)completed++;
    const active=last?.status==="started" && !terminal.has(state.job?.status);
    const card=create("div",null,"agent-card"+(isDone?" finished":active?" running":""));
    const elapsed=items.filter(e=>e.status==="completed").reduce((total,e)=>total+(e.duration_ms||0),0);
    const info=create("div");info.append(create("b",names[key]),create("small",isDone?dur(elapsed)+" · Terminé":active?"En cours…":"En attente"));
    if(last)info.append(create("small",last.detail));
    card.append(create("span",icon,"agent-icon "+key),info);grid.append(card);
  });
  $("#progress-count").textContent=completed+" / 4";
  $("#progress-bar").style.width=(completed/4*100)+"%";
  const last=state.events.at(-1);$("#progress-subtitle").textContent=last?last.detail:"Initialisation de la recherche…";
  if(terminal.has(state.job?.status) && state.job.status!=="completed")$("#progress-subtitle").textContent=label[state.job.status];
}
function renderTrace(){
  const list=$("#trace-list");list.replaceChildren();
  if(!state.events.length){list.append(create("li","Aucun événement pour le moment.","empty-state"));return;}
  state.events.forEach(e=>{
    const item=create("li",null,"trace-item "+e.status);const info=create("div");
    info.append(create("b",(names[e.stage]||e.stage)+" · "+({started:"Démarrage",completed:"Terminé",info:"Information",failed:"Échec",cancelled:"Annulé"}[e.status]||e.status)),create("p",e.detail+(e.duration_ms!=null?" · "+dur(e.duration_ms):"")));
    item.append(create("span",null,"trace-dot"),info,create("time",fmtTime(e.at)));list.append(item);
  });
}
function metric(title,value,detail){const card=create("div",null,"card metric");card.append(create("p",title),create("strong",value),create("small",detail));return card;}
function renderMetrics(report){
  const grid=$("#metric-grid");grid.hidden=!report;grid.replaceChildren();if(!report)return;
  const m=report.metrics;grid.append(metric("Sources",m.source_count,m.document_sources>0?m.document_sources+" passages locaux · "+m.web_sources+" web":m.reviewed_sources!=null?m.reviewed_sources+" examinée(s) · "+m.distinct_domains+" domaines":m.distinct_domains+" domaines distincts"),metric("Preuves",m.evidence_count,m.cited_sources+" sources citées"),metric("Couverture des citations",m.citation_coverage_pct+"%","Indicateur structurel"),metric("Durée",dur(m.duration_ms),m.iterations+" itération(s) · "+report.engine));
}
function citation(sid){return button("["+sid+"]",()=>{
  selectTab("sources");
  $$(".source-card").forEach(n=>n.classList.toggle("highlight",n.dataset.sourceId===sid));
  const target=$$(".source-card").find(n=>n.dataset.sourceId===sid);if(target)target.scrollIntoView({behavior:"smooth",block:"center"});
},"citation");}
function appendReferences(parent,ids){ids.forEach(sid=>{parent.append(document.createTextNode(" "),citation(sid));});}
function renderReport(report){
  const pane=$("#report-pane");pane.replaceChildren();
  $("#export-group").hidden=!report;
  if(!report){const box=create("div",null,"empty-state");box.append(create("span","≡","empty-icon"),create("h3",terminal.has(state.job.status)?"Aucun rapport disponible":"Le rapport se prépare"),create("p",terminal.has(state.job.status)?"Tu peux lancer une nouvelle recherche.":"Les résultats apparaîtront à la fin du workflow."));pane.append(box);return;}
  for(const sec of report.sections){
    const node=create("section",null,"report-sec");node.append(create("h3",sec.title));
    for(const para of sec.paragraphs){const p=create("p",para.text);appendReferences(p,para.source_ids);node.append(p);}
    pane.append(node);
  }
  const box=create("div",null,"warning-box");box.append(create("b",report.language==="fr"?"Limites et transparence":"Limitations and transparency"));
  const list=create("ul");[...report.warnings,...report.gaps].forEach(w=>list.append(create("li",w)));box.append(list);pane.append(box);
  const references=create("div",null,"print-references");references.append(create("h3","Sources"));
  report.sources.forEach(s=>references.append(create("p","["+s.id+"] "+s.title+" — "+(s.kind==="local"?s.location:s.url))));pane.append(references);
}
function safeLink(url,labelText){
  const a=create("a",labelText);
  try{const u=new URL(url);if(["https:","http:"].includes(u.protocol)){a.href=u.href;a.rel="noopener noreferrer";a.target="_blank";}}catch{}
  return a;
}
function renderSources(report){
  const pane=$("#sources-pane");pane.replaceChildren();$("#source-count-tab").textContent=report?.sources.length||0;
  if(!report?.sources.length){pane.append(create("div","Aucune source collectée.","empty-state"));return;}
  const list=create("div",null,"source-list");
  report.sources.forEach(s=>{
    const card=create("article",null,"source-card");card.dataset.sourceId=s.id;
    const meta=create("div",null,"meta");meta.append(create("span",s.id,"tag"),create("span",s.domain,"muted"),create("span",({paper:"Académique",documentation:"Documentation",article:"Article",web:"Web",local:"Document local"}[s.kind]||s.kind),"tag"));
    if(report.metrics.reviewed_sources!=null){
      meta.append(create("span",s.reviewed?"Examinée":"Collectée","tag"+(s.reviewed?" reviewed-tag":"")));
      if(s.relevance_score!=null)meta.append(create("span","Pertinence "+Math.round(s.relevance_score*100)+"/100","rank-label"));
    }
    if(s.kind==="local"){
      meta.append(create("span",s.location||"Passage","tag reviewed-tag"));
      card.append(meta,create("h3",s.title),create("p",s.snippet),create("small","Passage conservé dans le rapport · "+(s.chunk_id||"").slice(0,8)));
    }else card.append(meta,create("h3",s.title),create("p",s.snippet),safeLink(s.url,"Consulter la source ↗"));
    list.append(card);
  });pane.append(list);
}
function renderContext(report){
  const pane=$("#context-pane");pane.replaceChildren();pane.className=report?"":"context-empty";
  if(!report){pane.textContent="En attente du résultat final.";return;}
  const queries=create("section",null,"context-block");queries.append(create("h3","Plan de recherche"));
  report.queries.forEach(q=>{queries.append(create("p","["+q.id+"] "+q.text),create("small",q.purpose));});pane.append(queries);
  const evidence=create("section",null,"context-block");evidence.append(create("h3","Preuves retenues · "+report.evidence.length));
  if(!report.evidence.length)evidence.append(create("p","Aucune preuve retenue."));
  report.evidence.forEach(e=>{
    const item=create("div",null,"evidence-item");
    const p=create("p",e.claim);appendReferences(p,e.source_ids);
    if(e.id)item.append(create("small",e.id,"evidence-id"));
    item.append(p);
    if(e.supports?.length){
      const details=create("details",null,"quote-details");
      details.append(create("summary",(report.mode==="demo"?"Extraits du corpus local":"Extraits justificatifs")+" · "+e.supports.length));
      e.supports.forEach(support=>{
        const quote=create("blockquote",support.quote);appendReferences(quote,[support.source_id]);details.append(quote);
      });
      item.append(details);
    }
    evidence.append(item);
  });
  pane.append(evidence);
  const quality=create("section",null,"context-block");quality.append(create("h3","Couverture des requêtes"),create("p",report.metrics.query_coverage_pct+"% des requêtes liées à des preuves retenues."),create("small","Ne mesure pas l’exactitude factuelle."));pane.append(quality);
  const m=report.metrics;
  if(m.quote_checks!=null){
    const check=create("section",null,"context-block");
    check.append(create("h3","Traçabilité des preuves"));
    const line=create("div",null,"quality-detail");line.append(create("strong",m.accepted_quotes+" / "+m.quote_checks),create("span","Extraits exacts acceptés (toutes itérations)"));check.append(line);
    const bar=create("div",null,"quality-track");const fill=create("div");fill.style.width=(m.quote_checks?100*m.accepted_quotes/m.quote_checks:0)+"%";bar.append(fill);check.append(bar);
    check.append(create("small",report.mode==="demo"?"Extraits du corpus local, non vérifiés sur les pages originales.":"Contrôle textuel, pas une validation sémantique."));
    const calls=create("div",null,"quality-detail");calls.append(create("strong",m.mean_citations_per_paragraph??"—"),create("span","Citations par paragraphe en moyenne"));check.append(calls);
    const network=create("div",null,"quality-detail");network.append(create("strong",(m.model_calls??"—")+" / "+(m.search_calls??"—")),create("span","Appels Ollama / Tavily"));check.append(network);
    pane.append(check);
  }
}
function renderJob(){
  if(!state.job)return;
  renderJobHeader();renderProgress();renderTrace();renderMetrics(state.job.report);renderReport(state.job.report);renderSources(state.job.report);renderContext(state.job.report);
}
$("#cancel-btn").addEventListener("click",async()=>{if(!state.job)return;try{state.job=await api("/research/"+state.job.id+"/cancel",{method:"POST"});renderJob();}catch(e){notify(e.message,true);}});
$("#pin-btn").addEventListener("click",async()=>{if(!state.job)return;try{const r=await api("/research/"+state.job.id+"/pin",{method:"PATCH",body:JSON.stringify({pinned:!state.job.pinned})});state.job.pinned=r.pinned;renderJobHeader();loadRecent();}catch(e){notify(e.message,true);}});
function download(format){if(state.job?.report)window.location.assign("/api/research/"+state.job.id+"/export/"+format);}
$("#export-md").addEventListener("click",()=>download("md"));$("#export-json").addEventListener("click",()=>download("json"));
$("#copy-btn").addEventListener("click",async()=>{
  if(!state.job?.report)return;
  try{const r=await fetch("/api/research/"+state.job.id+"/export/md");if(!r.ok)throw Error("Export indisponible.");const text=await r.text();await navigator.clipboard.writeText(text);notify("Rapport copié.");}catch(e){notify("Copie indisponible : utilise l’export Markdown.",true);}
});
$("#print-btn").addEventListener("click",()=>{selectTab("report");window.print();});
let historyTimer;
$("#history-query").addEventListener("input",()=>{clearTimeout(historyTimer);historyTimer=setTimeout(loadHistory,240);});
$("#history-status").addEventListener("change",loadHistory);
async function loadHistory(){
  const sequence=++state.historySequence;
  try{
    const q=encodeURIComponent($("#history-query").value),status=encodeURIComponent($("#history-status").value);
    const data=await api("/research?q="+q+"&status="+status);
    if(sequence!==state.historySequence)return;
    const body=$("#history-body");body.replaceChildren();
    $("#history-empty").hidden=Boolean(data.items.length);$(".table-wrap").hidden=!data.items.length;
    data.items.forEach(job=>{
      const tr=create("tr"),question=create("td");question.append(button((job.pinned?"★ ":"")+job.question,()=>openJob(job.id),"link-button"));
      const badge=create("td");badge.append(create("span",label[job.status],"state "+job.status));
      const actions=create("td");const row=create("div",null,"row-actions");
      row.append(button(job.pinned?"★":"☆",async()=>{try{await api("/research/"+job.id+"/pin",{method:"PATCH",body:JSON.stringify({pinned:!job.pinned})});loadHistory();loadRecent();}catch(e){notify(e.message,true);}}));
      const del=button("Supprimer",()=>confirmDelete(job.id),"small-btn danger");del.disabled=!terminal.has(job.status);row.append(del);actions.append(row);
      tr.append(question,create("td",modeLabels[job.request.mode]||job.request.mode),badge,create("td",job.metrics?.source_count??"—"),create("td",fmtDate(job.created_at)),actions);body.append(tr);
    });
  }catch(e){notify(e.message,true);}
}
function confirmDelete(id){
  const dialog=$("#delete-dialog");
  dialog.returnValue="cancel";dialog.showModal();
  dialog.addEventListener("close",async()=>{if(dialog.returnValue!=="delete")return;
    try{await api("/research/"+id,{method:"DELETE"});if(state.job?.id===id){++state.token;stopMonitoring();state.job=null;$("#home-panel").hidden=false;$("#job-panel").hidden=true;}notify("Recherche supprimée.");loadHistory();loadRecent();}catch(e){notify(e.message,true);}
  },{once:true});
}
function barRows(parent,items,total){
  parent.replaceChildren();
  items.forEach(([name,value])=>{
    const row=create("div",null,"bar-row"),track=create("div",null,"bar-track"),fill=create("div",null,"bar-fill");
    fill.style.width=(total?100*value/total:0)+"%";track.append(fill);row.append(create("span",name),track,create("span",value,"bar-val"));parent.append(row);
  });
}
async function loadStats(){
  try{
    const d=await api("/stats"),grid=$("#stats-grid");grid.replaceChildren(
      metric("Recherches",d.total,d.statuses.completed+" terminées"),metric("Sources collectées",d.sources,d.evidence+" preuves retenues"),
      metric("Couverture moyenne",d.mean_citation_coverage_pct+"%","Paragraphes avec citation"),metric("Durée moyenne",dur(d.mean_duration_ms),"Rapports terminés"));
    barRows($("#status-bars"),Object.entries(d.statuses).map(([k,v])=>[label[k],v]),d.total);
    barRows($("#mode-bars"),[["Démo",d.demo],["Web",d.live],["Documents",d.documents||0],["Hybride",d.hybrid||0]],d.demo+d.live+(d.documents||0)+(d.hybrid||0));
  }catch(e){notify(e.message,true);}
}
$("#refresh-stats").addEventListener("click",loadStats);
function renderSettings(){
  const root=$("#settings-cards");root.replaceChildren();
  const h=state.health;
  const entries=[
    ["Orchestration",h?.engine||"—","LangGraph si installé, moteur natif sinon."],
    ["Modèle local",h?.model||"Non configuré","Connexion non vérifiée. Le mode live nécessite Ollama."],
    ["Recherche web",h?.live_configured?"Configurée":"Non configurée","Clé Tavily requise côté serveur."],
    ["Stockage","SQLite","Historique, passages et vecteurs persistés localement."],
    ["Embeddings",h?.embedding_model||"—","Modèle configuré ; disponibilité vérifiée à l’indexation."],
  ];
  entries.forEach(([title,value,desc])=>{const card=create("div",null,"card setting-card");card.append(create("h2",title),create("strong",value),create("p",desc,"help"));root.append(card);});
}
$("#refresh-health").addEventListener("click",refreshHealth);
function renderDocumentSelection(){
  const root=$("#doc-selection"),selected=new Set($$("#doc-selection input:checked").map(n=>n.value));root.replaceChildren();
  if(!state.documents.length){root.append(create("p","Aucun document : importe un fichier dans la bibliothèque.","help"));return;}
  for(const d of state.documents){const label=create("label",null,"doc-choice"),input=create("input");input.type="checkbox";input.value=d.id;input.checked=selected.has(d.id);label.append(input,create("span",d.name),create("small",d.chunks+" passages"));root.append(label);}
}
async function loadDocuments(){
  try{
    const data=await api("/documents");state.documents=data.items;$("#doc-nav-count").textContent=data.items.length;
    $("#doc-metrics").replaceChildren(metric("Documents",data.items.length,"Dans ta bibliothèque"),metric("Passages",data.total_chunks,"Indexés dans SQLite"),metric("Index vectoriel",data.items.filter(d=>d.model===data.embedding_model).length,"Modèle "+data.embedding_model+" · "+(data.vector_backend||"python")));
    $("#library-summary").textContent=data.items.length+" document(s) disponible(s)";
    renderDocumentList();renderDocumentSelection();
  }catch(e){if(state.view==="documents")notify(e.message,true);}
}
function renderDocumentList(){
  const root=$("#doc-list"),q=$("#doc-filter").value.toLowerCase();root.replaceChildren();const docs=state.documents.filter(d=>d.name.toLowerCase().includes(q));
  if(!docs.length){const empty=create("div",null,"library-empty");empty.append(create("span","▤","file-symbol"),create("h3",q?"Aucun résultat":"Ta bibliothèque est vide"),create("p",q?"Modifie le filtre.":"Importe ton premier document pour commencer."));root.append(empty);return;}
  for(const d of docs){
    const row=create("article",null,"doc-row"),ico=create("div",d.name.split(".").pop().toUpperCase(),"doc-type"),info=create("div",null,"doc-info");
    info.append(create("h3",d.name),create("p",d.chunks+" passages · "+Math.max(1,Math.round(d.size/1024))+" Ko"),create("span",d.model?"Vecteurs · "+d.model:"Index lexical","tag"+(d.model?" reviewed-tag":"")));
    const actions=create("div",null,"doc-actions");
    actions.append(button("Passages",()=>openPreview(d)),button("Rechercher",()=>{home();$("#mode").value="documents";updateMode();$$("#doc-selection input").forEach(n=>n.checked=n.value===d.id);$("#question").focus();}));
    if(!d.model||d.model!==state.health?.embedding_model){
      const reindex=button("Vectoriser",async()=>{reindex.disabled=true;reindex.textContent="Indexation…";try{await api("/documents/"+d.id+"/embeddings",{method:"POST"});await loadDocuments();notify("Embeddings créés.");}catch(e){notify(e.message,true);}finally{reindex.disabled=false;reindex.textContent="Vectoriser";}});
      actions.append(reindex);
    }
    actions.append(button("Supprimer",async()=>{if(!window.confirm("Supprimer "+d.name+" de la bibliothèque ? Les anciens rapports en conservent leurs extraits."))return;try{await api("/documents/"+d.id,{method:"DELETE"});if(state.preview?.id===d.id)closePreview();await loadDocuments();notify("Document supprimé.");}catch(e){notify(e.message,true);}},"small-btn danger"));
    row.append(ico,info,actions);root.append(row);
  }
}
function closePreview(){state.preview=null;$("#preview-card").hidden=true;}
async function openPreview(d){state.preview={id:d.id,offset:0,total:d.chunks};$("#preview-title").textContent=d.name;$("#preview-caption").textContent=d.chunks+" passages · extraits conservés localement";$("#preview-list").replaceChildren();$("#preview-card").hidden=false;await nextPreview();$("#preview-card").scrollIntoView({behavior:"smooth",block:"start"});}
async function nextPreview(){
  const preview=state.preview;if(!preview)return;const more=$("#preview-more");more.disabled=true;
  try{const data=await api("/documents/"+preview.id+"/passages?offset="+preview.offset);if(state.preview!==preview)return;
    for(const p of data.items){const item=create("article",null,"passage-row");item.append(create("small",p.location+" · Passage "+p.ordinal),create("p",p.text));$("#preview-list").append(item);}preview.offset+=data.items.length;more.hidden=preview.offset>=preview.total||!data.items.length;
  }catch(e){notify(e.message,true);}finally{more.disabled=false;}
}
$("#doc-refresh").addEventListener("click",loadDocuments);
$("#doc-filter").addEventListener("input",renderDocumentList);
$("#preview-more").addEventListener("click",nextPreview);
$("#preview-close").addEventListener("click",closePreview);
$("#doc-file").addEventListener("change",()=>{$("#file-name").textContent=$("#doc-file").files[0]?.name||"PDF, TXT, DOCX";});
const drop=$("#dropzone");
drop.addEventListener("dragover",e=>{e.preventDefault();drop.classList.add("dragover");});
drop.addEventListener("dragleave",()=>drop.classList.remove("dragover"));
drop.addEventListener("drop",e=>{e.preventDefault();drop.classList.remove("dragover");if(!e.dataTransfer.files.length)return;const dt=new DataTransfer();dt.items.add(e.dataTransfer.files[0]);$("#doc-file").files=dt.files;$("#doc-file").dispatchEvent(new Event("change"));});
$("#doc-upload").addEventListener("submit",async e=>{
  e.preventDefault();const file=$("#doc-file").files[0],btn=$("#upload-btn"),status=$("#upload-state");
  if(!file){status.textContent="Sélectionne un fichier.";return;}
  if(file.size>10*1024*1024){status.textContent="Fichier limité à 10 Mo.";return;}
  btn.disabled=true;status.textContent="Extraction et indexation en cours…";
  try{const d=await api("/documents?filename="+encodeURIComponent(file.name)+"&semantic="+$("#doc-semantic").checked,{method:"POST",headers:{"Content-Type":"application/octet-stream"},body:file});
    $("#doc-file").value="";$("#file-name").textContent="PDF, TXT, DOCX";status.textContent=d.chunks+" passages indexés avec succès.";await loadDocuments();
  }catch(err){status.textContent=err.message;notify(err.message,true);}finally{btn.disabled=false;}
});
refreshHealth();loadRecent();
