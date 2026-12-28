"""A bounded, conditional workflow with native and optional LangGraph runtimes."""
from time import perf_counter
from typing import Callable
from typing_extensions import TypedDict
from importlib.util import find_spec
from .agents import Planner, Verifier, Writer, text
from .models import Query, Source, Evidence, Section, ResearchReport, ResearchRequest, Metrics
from .providers import Providers, merge_sources
from .quality import rank_sources, select_sources
from .config import Settings

class Cancelled(RuntimeError): pass

class State(TypedDict, total=False):
    queries: list[Query]
    pending: list[Query]
    sources: list[Source]
    evidence: list[Evidence]
    gaps: list[str]
    follow_up: list
    iteration: int
    title: str
    sections: list[Section]
    warnings: list[str]
    checked: int
    accepted: int

def engine_name(settings):
    if settings.engine not in {"auto", "native", "langgraph"}:
        raise ValueError("RESEARCHAI_ENGINE: auto, native ou langgraph.")
    available = find_spec("langgraph") is not None
    if settings.engine == "langgraph" and not available:
        raise RuntimeError("LangGraph demandé mais non installé. pip install -r requirements-langgraph.txt")
    return "langgraph" if available and settings.engine != "native" else "native"

def execute(request: ResearchRequest, settings: Settings, providers: Providers | None = None,
            emit: Callable | None = None, cancelled: Callable | None = None) -> ResearchReport:
    p = providers or Providers(settings)
    emit = emit or (lambda *args, **kwargs: None)
    cancelled = cancelled or (lambda: False)
    engine = engine_name(settings)
    start = perf_counter()
    stage_ms = {}
    model_start = p.model_calls
    search_start = p.search_calls
    doc_start = p.document_search_calls
    max_rounds = {"quick":1, "standard":2, "deep":3}[request.depth]
    warnings = [text(request,"Mode démo : corpus local, aucun LLM ni recherche Internet.","Demo mode: local corpus, no LLM or web searches.")] if request.mode == "demo" else [
        text(request,"Les sources web et l'évaluation du LLM ne garantissent pas l'exactitude des affirmations. Consulte les pages originales.",
             "Web snippets and LLM review do not guarantee factual accuracy. Consult original pages."),
        text(request,"Les extraits sont contrôlés textuellement ; leur présence ne prouve ni la véracité ni le lien logique avec l’affirmation.",
             "Quotes are checked textually; their presence does not prove truth or logical entailment.")]
    if request.mode=="documents":
        warnings=[text(request,"Recherche dans les documents locaux uniquement. Le classement est un indicateur de pertinence, pas de vérité.","Local documents only. Ranking measures relevance, not truth.")]
    elif request.mode=="hybrid":
        warnings.append(text(request,"Les requêtes web dérivent uniquement de la question initiale ; aucun passage local n’est utilisé pour reformuler des requêtes Tavily.","Web queries derive only from the original question; local passages are never used to reformulate Tavily queries."))
    initial: State = {"queries": [], "pending":[], "sources":[], "evidence":[], "gaps":[], "follow_up":[],
                      "iteration":0,"warnings":warnings,"checked":0,"accepted":0}

    def check():
        if cancelled():
            raise Cancelled()

    def tracked(stage, detail, fn, summary):
        check()
        emit(stage,"started",detail,None)
        t = perf_counter()
        out = fn()
        check()
        elapsed=round((perf_counter()-t)*1000)
        stage_ms[stage]=stage_ms.get(stage,0)+elapsed
        emit(stage,"completed",summary(out),elapsed)
        return out

    def planner(s):
        qs = tracked("planner","Décomposition de la question",lambda: Planner(p).run(request),lambda v:f"{len(v)} requête(s) planifiée(s)")
        return {"queries":qs,"pending":qs}

    def researcher(s):
        incoming = tracked("researcher",f"Collecte — itération {s['iteration']+1}",
                           lambda:p.search_many(s["pending"],request),lambda v:f"{len(v)} résultat(s) avant déduplication")
        if request.mode=="hybrid":
            # Reserve capacity for both types before global deduplication.
            local=merge_sources([], [v for v in incoming if v.kind=="local"],limit=12)
            web=merge_sources([], [v for v in incoming if v.kind!="local"],limit=12)
            incoming=local+web
        merged = merge_sources(s["sources"],incoming)
        emit("researcher","info",f"{len(merged)} source(s) distincte(s)",None)
        return {"sources":merged,"iteration":s["iteration"]+1,"warnings":s["warnings"]+p.drain_warnings()}

    def verifier(s):
        ranked = rank_sources(request.question,s["queries"],s["sources"],request.focus=="academic")
        limit={"quick":4,"standard":6,"deep":8}[request.depth]
        if request.mode=="hybrid":
            local=[src for src in ranked if src.kind=="local"];web=[src for src in ranked if src.kind!="local"]
            selected=select_sources(local,limit//2)+select_sources(web,limit//2)
            selected+=select_sources(ranked,limit-len(selected),exclude=[src.id for src in selected])
        else:selected = ranked if request.mode=="demo" else select_sources(ranked,limit)
        selected_ids = {src.id for src in selected}
        ev,gaps,follow,checked,accepted = tracked("verifier",f"Contrôle textuel de {len(selected)} source(s)",
                            lambda:Verifier(p).run(request,selected,s["queries"]),
                            lambda out:f"{len(out[0])} preuve(s), {out[4]}/{out[3]} extrait(s) valides")
        marked = [src.model_copy(update={"reviewed":src.reviewed or src.id in selected_ids}) for src in ranked]
        return {"sources":marked,"evidence":ev,"gaps":gaps,"follow_up":follow,
                "checked":s["checked"]+checked,"accepted":s["accepted"]+accepted}

    def needs_more(s):
        if request.mode in {"demo","documents","hybrid"} or s["iteration"] >= max_rounds:
            return "write"
        unique = {q.text.casefold().strip() for q in s["queries"]}
        has_follow = any(d.text.casefold().strip() not in unique for d in s["follow_up"])
        covered = {qid for e in s["evidence"] for qid in e.query_ids}
        coverage = len(covered)/max(1,len(s["queries"]))
        weak = len(s["evidence"]) < {"quick":1,"standard":2,"deep":3}[request.depth] or coverage < .67
        return "refine" if has_follow and (not s["evidence"] or (s["gaps"] and weak)) else "write"

    def refine(s):
        def work():
            known = {q.text.casefold().strip() for q in s["queries"]}
            new = []
            for draft in s["follow_up"]:
                key = draft.text.casefold().strip()
                if key not in known and len(new) < (1 if request.depth=="standard" else 2):
                    new.append(Query(id=f"Q{len(s['queries'])+len(new)+1}",text=draft.text,purpose=draft.purpose))
                    known.add(key)
            return new
        new = tracked("planner","Affinement des requêtes",work,lambda v:f"{len(v)} requête(s) complémentaire(s)")
        return {"queries":s["queries"]+new,"pending":new}

    def writer(s):
        title,sections,fallback = tracked("writer","Rédaction à partir des preuves",
                         lambda: Writer(p).run(request,s["evidence"],s["gaps"]),
                         lambda out:f"{len(out[1])} section(s) produite(s)")
        w = list(s["warnings"])
        if fallback:
            w.append(text(request,"Citations invalides : rapport remplacé par les preuves retenues.","Invalid citations: report replaced with retained evidence."))
        if not s["evidence"]:
            w.append(text(request,"Aucune affirmation étayée n'a été retenue.","No supported claims were retained."))
        return {"title":title,"sections":sections,"warnings":w}

    if engine == "langgraph":
        from langgraph.graph import StateGraph, START, END
        graph = StateGraph(State)
        for name, node in [("plan",planner),("search",researcher),("verify",verifier),("refine",refine),("write",writer)]:
            graph.add_node(name,node)
        graph.add_edge(START,"plan")
        graph.add_edge("plan","search")
        graph.add_edge("search","verify")
        graph.add_conditional_edges("verify",needs_more,{"refine":"refine","write":"write"})
        graph.add_edge("refine","search")
        graph.add_edge("write",END)
        state = graph.compile().invoke(initial,{"recursion_limit":25})
    else:
        state = initial
        state.update(planner(state))
        while True:
            state.update(researcher(state))
            state.update(verifier(state))
            if needs_more(state) != "refine":
                break
            state.update(refine(state))
        state.update(writer(state))

    check()
    cited = {sid for section in state["sections"] for para in section.paragraphs for sid in para.source_ids}
    paragraphs = [para for section in state["sections"] for para in section.paragraphs]
    covered = {qid for evidence in state["evidence"] for qid in evidence.query_ids}
    metrics = Metrics(
        source_count=len(state["sources"]), cited_sources=len(cited), evidence_count=len(state["evidence"]),
        query_coverage_pct=round(100*len(covered & {q.id for q in state["queries"]})/max(1,len(state["queries"]))),
        citation_coverage_pct=round(100*sum(bool(p.source_ids) for p in paragraphs)/max(1,len(paragraphs))),
        distinct_domains=len({s.domain for s in state["sources"]}), iterations=state["iteration"],
        duration_ms=round((perf_counter()-start)*1000),
        reviewed_sources=sum(src.reviewed for src in state["sources"]),
        quote_checks=state["checked"],accepted_quotes=state["accepted"],
        mean_citations_per_paragraph=round(sum(len(para.source_ids) for para in paragraphs)/max(1,len(paragraphs)),2),
        model_calls=p.model_calls-model_start,search_calls=p.search_calls-search_start,stage_durations_ms=stage_ms,
        document_sources=sum(src.kind=="local" for src in state["sources"]),web_sources=sum(src.kind!="local" for src in state["sources"]) if request.mode!="demo" else 0,document_search_calls=p.document_search_calls-doc_start)
    emit("quality","completed","Contrôle textuel et structurel terminé",None)
    return ResearchReport(question=request.question,mode=request.mode,depth=request.depth,language=request.language,
            engine=engine,title=state["title"],sections=state["sections"],sources=state["sources"],queries=state["queries"],
            evidence=state["evidence"],metrics=metrics,warnings=state["warnings"],gaps=state["gaps"])
