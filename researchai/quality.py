"""Deterministic lexical ranking and exact-snippet provenance checks.

These checks constrain traceability; neither a lexical score nor an exact quote
proves that a claim is factually correct or logically entailed.
"""
import re
import unicodedata
from urllib.parse import urlsplit
from .models import Evidence, SupportQuote

STOP = set("a an the and or of for to in on is are how what which do does about le la les un une des du de et ou en sur dans pour est sont comment quel quels quelle quelles au aux ce ces avec par ce qu qui que il elle se peut peuvent".split())
PAPER_HOSTS = {"arxiv.org", "aclanthology.org", "openreview.net", "pubmed.ncbi.nlm.nih.gov",
               "doi.org", "nature.com", "link.springer.com", "ieee.org", "ieeexplore.ieee.org",
               "dl.acm.org", "science.org", "sciencedirect.com", "biorxiv.org", "medrxiv.org"}
DOC_HOSTS = {"docs.langchain.com","docs.ollama.com","pytorch.org","tensorflow.org","openai.com","anthropic.com","huggingface.co"}

def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).split())

def keywords(text):
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return {w for w in re.findall(r"[a-z0-9]+",text) if w not in STOP and len(w) > 1}

def host_matches(host, candidates):
    host = host.lower().removeprefix("www.").split(":")[0]
    return any(host==name or host.endswith("."+name) for name in candidates)

def source_kind(url):
    host = urlsplit(str(url)).hostname or ""
    if host_matches(host,PAPER_HOSTS): return "paper"
    if host_matches(host,DOC_HOSTS) and ("docs." in host or "/docs" in str(url)):return "documentation"
    return "web"

def rank_sources(question, queries, sources, academic=False):
    qtokens = keywords(question)
    query_by_id = {q.id:keywords(q.text) for q in queries}
    ranked=[]
    for s in sources:
        title=keywords(s.title);snippet=keywords(s.snippet)
        overlap=lambda a,b:len(a&b)/max(1,len(a))
        lexical=max(overlap(qtokens,title|snippet), max((overlap(query_by_id.get(qid,set()),title|snippet) for qid in s.query_ids),default=0))
        title_match=overlap(qtokens,title)
        provider=s.retrieval_score if s.retrieval_score is not None else lexical
        # Primary-domain heuristic is a ranking feature, not a trust score.
        kind_bonus=(.13 if academic else .07) if s.kind=="paper" else (.04 if s.kind=="documentation" else 0)
        score=min(1.,.49*provider+.35*lexical+.12*title_match+kind_bonus)
        ranked.append(s.model_copy(update={"relevance_score":round(score,3)}))
    return sorted(ranked,key=lambda s:(-s.relevance_score,s.id))

def select_sources(ranked, limit, exclude=()):
    """Prefer diversity and coverage, then fill the remaining slots by relevance."""
    remaining=[s for s in ranked if s.id not in set(exclude)]
    chosen=[];domains={};covered=set()
    while remaining and len(chosen)<limit:
        def priority(s):
            return (s.relevance_score or 0)+.10*bool(set(s.query_ids)-covered)-.14*domains.get(s.domain,0)
        source=max(remaining,key=priority)
        chosen.append(source);remaining.remove(source)
        covered.update(source.query_ids);domains[source.domain]=domains.get(source.domain,0)+1
    return chosen

def exact_support(quote, snippet):
    q=normalize(quote)
    # Require a substantive contiguous excerpt. Case and punctuation must match
    # after Unicode and whitespace normalization; no fuzzy invented quotations.
    return len(q)>=12 and len(re.findall(r"\w+",q))>=3 and q in normalize(snippet)

def validate_evidence(drafts, sources, initial_id=1):
    by_id={s.id:s for s in sources}
    results=[]; seen=set(); attempted=accepted=0
    for draft in drafts:
        claim=normalize(draft.claim)
        key=claim.casefold()
        if not claim or key in seen or re.search(r"\[(?:S|E)\d+\]",claim):continue
        supports=[];seen_ids=set()
        for support in draft.supports[:2]:
            attempted+=1
            source=by_id.get(support.source_id)
            if source is None or support.source_id in seen_ids or not exact_support(support.quote,source.snippet):
                continue
            quote=normalize(support.quote)
            supports.append(SupportQuote(source_id=source.id,quote=quote))
            seen_ids.add(source.id);accepted+=1
        if not supports:continue
        ids=[s.source_id for s in supports]
        qids=list(dict.fromkeys(qid for sid in ids for qid in by_id[sid].query_ids))
        results.append(Evidence(id=f"E{initial_id+len(results)}",claim=claim,source_ids=ids,query_ids=qids,supports=supports))
        seen.add(key)
    return results,attempted,accepted
